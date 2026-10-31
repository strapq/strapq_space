"""
B: exact money — NUMERIC columns + Decimal arithmetic (in-memory SQLite, no network).

Run:  python -m pytest tests/test_b_money.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from decimal import Decimal

from sqlalchemy import Numeric, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, Order, Payment, WalletTransaction  # noqa: E402
from services.money import D, money, add, sub, pct, to_kobo, from_kobo  # noqa: E402
from services import ledger  # noqa: E402
from services.commission import deduct_commission  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@test.local", password_hash="x", full_name="Ada Obi", phone="0800",
             roles=["driver"], active_role="driver", wallet_balance=0, current_debt=0,
             max_debt_allowed=2000, min_wallet_balance=0)
    d.update(kw)
    return User(**d)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


# ── helpers ───────────────────────────────────────────────────────────────────

def test_helpers_are_exact_and_half_up():
    assert pct(1234.55, 0.02) == 24.69          # 24.691
    assert pct(1234.25, 0.02) == 24.69          # 24.685 → half-up (float math gives 24.68)
    assert to_kobo(0.1 + 0.2) == 30
    assert to_kobo(19.99) == 1999               # int(19.99*100) == 1998 with floats
    assert from_kobo(1999) == 19.99
    assert add(0.1, 0.2) == 0.3
    assert sub(100, 99.99) == 0.01
    assert money(None) == 0.0 and D(None) == Decimal(0)
    assert isinstance(add(1, 2), float)


def test_money_columns_are_numeric():
    cols = {
        (User, "wallet_balance"), (User, "current_debt"), (Order, "delivery_fee"),
        (Order, "total_price"), (Order, "commission_amount"), (Payment, "amount"),
        (WalletTransaction, "amount"), (WalletTransaction, "balance_after"),
    }
    for model, name in cols:
        t = model.__table__.c[name].type
        assert isinstance(t, Numeric), f"{model.__name__}.{name} is {t!r}"
        assert (t.precision, t.scale) == (14, 2)
    rate = Order.__table__.c["commission_rate"].type
    assert isinstance(rate, Numeric) and (rate.precision, rate.scale) == (6, 4)


# ── ledger / commission keep 2dp ──────────────────────────────────────────────

def test_topup_and_dva_credit_exact():
    async def scenario():
        engine, db = await _db()
        u = _user(wallet_balance=0.1, current_debt=0.2, paystack_customer_code="CUS_1")
        db.add(u)
        db.add(Payment(user_id=u.id, reference="ref_top", amount=0.2, payment_type="wallet_topup"))
        await db.commit()

        r = await ledger.complete_payment(db, "ref_top", {"status": "success", "amount": 20, "currency": "NGN"},
                                          source="verify")
        assert r["status"] == "success" and r["balance"] == 0.3

        r = await ledger.credit_dva_deposit(db, {"status": "success", "amount": 1099, "currency": "NGN",
                                                 "reference": "dva_1", "customer": {"customer_code": "CUS_1"}})
        assert r["debt_recovered"] == 0.2
        fresh = (await db.execute(select(User).where(User.id == u.id)
                                  .execution_options(populate_existing=True))).scalar_one()
        assert fresh.wallet_balance == 11.09        # 0.3 + (10.99 - 0.2)
        assert fresh.current_debt == 0
        await engine.dispose()
    run(scenario())


def test_commission_deduction_exact_with_debt():
    async def scenario():
        engine, db = await _db()
        d = _user(wallet_balance=10.0)
        db.add(d)
        await db.flush()
        o = Order(id=str(uuid.uuid4()), tracking_code="STQ-MONEY001", merchant_id=d.id,
                  assigned_driver_id=d.id, order_type="delivery", status="delivered", delivery_fee=1234.25)
        db.add(o)
        await db.commit()

        r = await deduct_commission(o, db)
        assert r["amount"] == 24.69
        assert r["debt_created"] == 14.69
        fresh = (await db.execute(select(User).where(User.id == d.id)
                                  .execution_options(populate_existing=True))).scalar_one()
        assert fresh.wallet_balance == 0 and fresh.current_debt == 14.69
        order = (await db.execute(select(Order).where(Order.id == o.id)
                                  .execution_options(populate_existing=True))).scalar_one()
        assert order.commission_amount == 24.69 and order.commission_rate == 0.02
        assert isinstance(order.commission_amount, float)
        await engine.dispose()
    run(scenario())
