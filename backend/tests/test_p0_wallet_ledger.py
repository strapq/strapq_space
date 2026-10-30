"""
P0-3 wallet / Paystack ledger tests. In-memory SQLite, Paystack faked — no network.

Run:  python -m pytest tests/test_p0_wallet_ledger.py -q
"""
import asyncio
import hashlib
import hmac
import json
import pathlib
import sys
import types
import uuid

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from dependencies import get_current_user  # noqa: E402
from models import User, Payment, WalletTransaction  # noqa: E402
from services.ledger import complete_payment, credit_dva_deposit, settle_withdrawal  # noqa: E402
import routers.wallet as wallet_router  # noqa: E402

SECRET = "sk_test_ledger"


def run(coro):
    return asyncio.run(coro)


async def _session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, maker()


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    defaults = dict(
        id=uid, email=f"{uid[:8]}@test.local", password_hash="x", full_name="Test User",
        phone="0800", roles=["merchant"], active_role="merchant",
        wallet_balance=0, current_debt=0, max_debt_allowed=0, min_wallet_balance=0,
    )
    defaults.update(kw)
    return User(**defaults)


def _charge(reference, naira, *, channel="card", customer_code=None, currency="NGN", status="success"):
    return {
        "status": status, "reference": reference, "amount": int(round(naira * 100)),
        "currency": currency, "channel": channel,
        "customer": {"customer_code": customer_code} if customer_code else {},
    }


async def _count(db, ref, tx_type):
    return (await db.execute(
        select(func.count()).select_from(WalletTransaction).where(
            WalletTransaction.reference == ref, WalletTransaction.transaction_type == tx_type)
    )).scalar_one()


async def _balance(db, user_id):
    return (await db.execute(select(User.wallet_balance).where(User.id == user_id))).scalar_one()


async def _topup_fixture(db, amount=5000.0):
    user = _user()
    db.add(user)
    ref = f"wal_{uuid.uuid4().hex[:12]}"
    db.add(Payment(user_id=user.id, reference=ref, amount=amount, payment_type="wallet_topup"))
    await db.commit()
    return user.id, ref


# ── complete_payment ──────────────────────────────────────────────────────────

def test_topup_replay_credits_once():
    async def scenario():
        engine, db = await _session()
        uid, ref = await _topup_fixture(db)
        r1 = await complete_payment(db, ref, _charge(ref, 5000), source="webhook")
        r2 = await complete_payment(db, ref, _charge(ref, 5000), source="webhook")
        r3 = await complete_payment(db, ref, _charge(ref, 5000), source="verify")
        assert r1["status"] == "success"
        assert r2["status"] == r3["status"] == "already_processed"
        assert await _balance(db, uid) == 5000
        assert await _count(db, ref, "topup") == 1
        await engine.dispose()
    run(scenario())


def test_concurrent_winner_blocks_second_credit_via_unique_index():
    """Simulates the race: another worker already wrote the ledger row."""
    async def scenario():
        engine, db = await _session()
        uid, ref = await _topup_fixture(db)
        db.add(WalletTransaction(user_id=uid, transaction_type="topup", amount=5000,
                                 balance_before=0, balance_after=5000, reference=ref))
        await db.commit()
        r = await complete_payment(db, ref, _charge(ref, 5000), source="verify")
        assert r["status"] == "already_processed"
        assert await _balance(db, uid) == 0  # rolled back, no second credit
        assert await _count(db, ref, "topup") == 1
        await engine.dispose()
    run(scenario())


def test_amount_mismatch_credits_nothing():
    async def scenario():
        engine, db = await _session()
        uid, ref = await _topup_fixture(db, amount=5000)
        r = await complete_payment(db, ref, _charge(ref, 100), source="webhook")
        assert r["status"] == "amount_mismatch"
        assert await _balance(db, uid) == 0
        assert await _count(db, ref, "topup") == 0
        pay = (await db.execute(select(Payment).where(Payment.reference == ref))).scalar_one()
        assert pay.status == "amount_mismatch"
        await engine.dispose()
    run(scenario())


def test_non_ngn_or_failed_charge_credits_nothing():
    async def scenario():
        engine, db = await _session()
        uid, ref = await _topup_fixture(db)
        assert (await complete_payment(db, ref, _charge(ref, 5000, currency="USD"), source="verify"))["status"] == "not_successful"
        assert (await complete_payment(db, ref, _charge(ref, 5000, status="failed"), source="verify"))["status"] == "not_successful"
        assert await _balance(db, uid) == 0
        await engine.dispose()
    run(scenario())


def test_paystack_amount_is_authoritative_when_overpaid():
    async def scenario():
        engine, db = await _session()
        uid, ref = await _topup_fixture(db, amount=5000)
        await complete_payment(db, ref, _charge(ref, 6000), source="verify")
        assert await _balance(db, uid) == 6000
        await engine.dispose()
    run(scenario())


# ── DVA deposits ──────────────────────────────────────────────────────────────

def test_dva_deposit_recovers_debt_first_and_replays_once():
    async def scenario():
        engine, db = await _session()
        user = _user(wallet_balance=0, current_debt=1500, debt_blocked=True,
                     paystack_customer_code="CUS_abc", dva_bank_name="Wema")
        db.add(user)
        await db.commit()
        uid = user.id
        data = _charge("dva_ref_1", 4000, channel="dedicated_nuban", customer_code="CUS_abc")
        r1 = await credit_dva_deposit(db, data)
        r2 = await credit_dva_deposit(db, data)
        assert r1["status"] == "success" and r1["debt_recovered"] == 1500
        assert r2["status"] == "already_processed"
        u = (await db.execute(select(User).where(User.id == uid))).scalar_one()
        await db.refresh(u)
        assert u.wallet_balance == 2500
        assert u.current_debt == 0 and u.debt_blocked is False
        assert await _count(db, "dva_ref_1", "dva_deposit") == 1
        assert await _count(db, "dva_ref_1", "debt_recovery") == 1
        await engine.dispose()
    run(scenario())


# ── withdrawals ───────────────────────────────────────────────────────────────

async def _pending_withdrawal(db, *, balance_after=500.0, amount=1000.0, status="pending"):
    user = _user(wallet_balance=balance_after)
    db.add(user)
    ref = f"wdl_{uuid.uuid4().hex}"
    db.add(WalletTransaction(user_id=user.id, transaction_type="withdrawal", amount=-amount,
                             balance_before=balance_after + amount, balance_after=balance_after,
                             reference=ref, status=status))
    await db.commit()
    return user.id, ref


def test_failed_withdrawal_refunded_exactly_once():
    async def scenario():
        engine, db = await _session()
        uid, ref = await _pending_withdrawal(db)
        r1 = await settle_withdrawal(db, ref, "failed")
        r2 = await settle_withdrawal(db, ref, "failed")
        r3 = await settle_withdrawal(db, ref, "reversed")
        assert r1["status"] == "refunded"
        assert r2["status"] == r3["status"] == "already_processed"
        assert await _balance(db, uid) == 1500
        assert await _count(db, ref, "withdrawal_refund") == 1
        await engine.dispose()
    run(scenario())


def test_reversal_after_success_refunds_once():
    async def scenario():
        engine, db = await _session()
        uid, ref = await _pending_withdrawal(db)
        assert (await settle_withdrawal(db, ref, "success"))["status"] == "completed"
        assert (await settle_withdrawal(db, ref, "success"))["status"] == "already_processed"
        assert (await settle_withdrawal(db, ref, "reversed"))["status"] == "refunded"
        assert (await settle_withdrawal(db, ref, "reversed"))["status"] == "already_processed"
        assert await _balance(db, uid) == 1500
        await engine.dispose()
    run(scenario())


def test_legacy_refund_row_is_respected():
    async def scenario():
        engine, db = await _session()
        uid, ref = await _pending_withdrawal(db, status="completed")
        db.add(WalletTransaction(user_id=uid, transaction_type="withdrawal_refund", amount=1000,
                                 balance_before=500, balance_after=1500, reference=f"refund_{ref}"))
        await db.commit()
        assert (await settle_withdrawal(db, ref, "failed"))["status"] == "already_processed"
        assert await _balance(db, uid) == 500
        await engine.dispose()
    run(scenario())


# ── HTTP: webhook + withdraw endpoints ────────────────────────────────────────

def _app(db, user=None):
    app = FastAPI()
    app.include_router(wallet_router.router)

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    if user is not None:
        async def _cu():
            return (await db.execute(select(User).where(User.id == user))).scalar_one()
        app.dependency_overrides[get_current_user] = _cu
    return app


def _signed(payload: dict, secret=SECRET):
    body = json.dumps(payload).encode()
    sig = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    return body, {"x-paystack-signature": sig, "content-type": "application/json"}


@pytest.fixture
def quiet_notify(monkeypatch):
    async def _noop(*a, **k):
        return None
    monkeypatch.setattr(wallet_router, "notify_user", _noop)


def test_webhook_rejects_when_unconfigured_or_bad_signature(monkeypatch, quiet_notify):
    async def scenario():
        engine, db = await _session()
        app = _app(db)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            monkeypatch.setattr(wallet_router, "PAYSTACK_SECRET_KEY", "")
            body, headers = _signed({"event": "charge.success", "data": {}}, secret="")
            assert (await c.post("/api/webhooks/paystack", content=body, headers=headers)).status_code == 503

            monkeypatch.setattr(wallet_router, "PAYSTACK_SECRET_KEY", SECRET)
            body, headers = _signed({"event": "charge.success", "data": {}}, secret="wrong")
            assert (await c.post("/api/webhooks/paystack", content=body, headers=headers)).status_code == 401
        await engine.dispose()
    run(scenario())


def test_webhook_topup_replay_and_verify_credit_once(monkeypatch, quiet_notify):
    async def scenario():
        engine, db = await _session()
        uid, ref = await _topup_fixture(db, amount=2000)
        monkeypatch.setattr(wallet_router, "PAYSTACK_SECRET_KEY", SECRET)
        app = _app(db)
        body, headers = _signed({"event": "charge.success", "data": _charge(ref, 2000)})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            for _ in range(3):
                assert (await c.post("/api/webhooks/paystack", content=body, headers=headers)).status_code == 200
        r = await complete_payment(db, ref, _charge(ref, 2000), source="verify")
        assert r["status"] == "already_processed"
        assert await _balance(db, uid) == 2000
        assert await _count(db, ref, "topup") == 1
        await engine.dispose()
    run(scenario())


def test_card_charge_from_dva_customer_is_not_treated_as_dva(monkeypatch, quiet_notify):
    """Old handler credited ANY charge.success with a customer_code — double-crediting card top-ups."""
    async def scenario():
        engine, db = await _session()
        uid, ref = await _topup_fixture(db, amount=2000)
        await db.execute(User.__table__.update().where(User.id == uid).values(paystack_customer_code="CUS_x"))
        await db.commit()
        monkeypatch.setattr(wallet_router, "PAYSTACK_SECRET_KEY", SECRET)
        app = _app(db)
        body, headers = _signed({"event": "charge.success",
                                 "data": _charge(ref, 2000, channel="card", customer_code="CUS_x")})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            assert (await c.post("/api/webhooks/paystack", content=body, headers=headers)).status_code == 200
        assert await _balance(db, uid) == 2000
        assert await _count(db, ref, "dva_deposit") == 0
        await engine.dispose()
    run(scenario())


class _FakePaystack:
    """Stands in for httpx.AsyncClient inside routers.wallet."""
    transfer_ok = True
    calls = []

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        _FakePaystack.calls.append(url)
        if url.endswith("/transfer"):
            payload = {"status": True, "data": {"status": "pending"}} if _FakePaystack.transfer_ok \
                else {"status": False, "message": "Insufficient Paystack balance"}
        else:
            payload = {"status": True, "data": {"recipient_code": "RCP_1",
                                                "details": {"account_name": "T", "bank_name": "GTB"}}}
        return httpx.Response(200, json=payload)


def _withdraw_user(db, **kw):
    u = _user(wallet_balance=5000, bank_code="058", bank_account_number="0123456789", **kw)
    db.add(u)
    return u


def test_withdraw_debits_before_transfer_and_refunds_on_failure(monkeypatch, quiet_notify):
    async def scenario():
        engine, db = await _session()
        u = _withdraw_user(db)
        await db.commit()
        uid = u.id
        monkeypatch.setattr(wallet_router, "httpx", types.SimpleNamespace(AsyncClient=_FakePaystack))
        app = _app(db, user=uid)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            _FakePaystack.transfer_ok = True
            ok = await c.post("/api/wallet/withdraw", json={"amount": 1000})
            assert ok.status_code == 200, ok.text
            assert await _balance(db, uid) == 4000
            tx = (await db.execute(select(WalletTransaction).where(
                WalletTransaction.reference == ok.json()["reference"]))).scalar_one()
            assert tx.status == "pending" and tx.amount == -1000

            _FakePaystack.transfer_ok = False
            bad = await c.post("/api/wallet/withdraw", json={"amount": 1000})
            assert bad.status_code == 400
            assert await _balance(db, uid) == 4000  # debited then refunded once
            assert (await db.execute(select(func.count()).select_from(WalletTransaction)
                                     .where(WalletTransaction.transaction_type == "withdrawal_refund"))).scalar_one() == 1
        await engine.dispose()
    run(scenario())


def test_withdraw_blocked_while_in_debt(monkeypatch, quiet_notify):
    async def scenario():
        engine, db = await _session()
        u = _withdraw_user(db, current_debt=200)
        await db.commit()
        monkeypatch.setattr(wallet_router, "httpx", types.SimpleNamespace(AsyncClient=_FakePaystack))
        app = _app(db, user=u.id)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            r = await c.post("/api/wallet/withdraw", json={"amount": 1000})
        assert r.status_code == 400
        assert await _balance(db, u.id) == 5000
        await engine.dispose()
    run(scenario())

