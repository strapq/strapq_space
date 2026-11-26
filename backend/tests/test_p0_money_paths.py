"""
Unit tests for the P0 money / identity fixes. Runs on in-memory SQLite —
no live database, no Paystack.

Run:  python -m pytest tests/test_p0_money_paths.py -q
"""
import asyncio
import pathlib
import sys
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, Order, WalletTransaction  # noqa: E402
from services import order_state  # noqa: E402
from services.commission import deduct_commission  # noqa: E402
from services.delivery_completion import complete_delivery  # noqa: E402


def run(coro):
    return asyncio.run(coro)


async def _session() -> tuple:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, maker()


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    defaults = dict(
        id=uid, email=f"{uid[:8]}@test.local", password_hash="x", full_name="Test",
        phone="0800", roles=["merchant"], active_role="merchant",
        wallet_balance=0, current_debt=0, max_debt_allowed=0,
    )
    defaults.update(kw)
    return User(**defaults)


async def _delivery_fixture(db, *, status="in_transit", wallet=1000.0, fee=10000.0):
    merchant = _user()
    driver = _user(roles=["driver"], active_role="driver", wallet_balance=wallet)
    db.add_all([merchant, driver])
    await db.flush()
    order = Order(
        id=str(uuid.uuid4()), tracking_code=f"STQ-{uuid.uuid4().hex[:8].upper()}",
        merchant_id=merchant.id, assigned_driver_id=driver.id,
        order_type="delivery", status=status, delivery_fee=fee,
    )
    db.add(order)
    await db.commit()
    return merchant, driver, order


async def _commission_tx_count(db, order_id):
    return (await db.execute(
        select(func.count()).select_from(WalletTransaction)
        .where(WalletTransaction.transaction_type == "commission_deduct",
               WalletTransaction.reference.like(f"comm_{order_id}%"))
    )).scalar_one()


# ── P0-4: commission idempotency ────────────────────────────────────────────

def test_deduct_commission_charges_once():
    async def scenario():
        engine, db = await _session()
        _, driver, order = await _delivery_fixture(db, status="delivered")
        first = await deduct_commission(order, db)
        second = await deduct_commission(order, db)
        await db.refresh(driver)
        count = await _commission_tx_count(db, order.id)
        await engine.dispose()
        return first, second, driver.wallet_balance, count

    first, second, balance, count = run(scenario())
    assert first["status"] == "success" and first["amount"] == 200.0
    assert second["status"] == "already_deducted"
    assert balance == 800.0
    assert count == 1


def test_commission_debt_marks_settlement_pending():
    async def scenario():
        engine, db = await _session()
        _, driver, order = await _delivery_fixture(db, status="delivered", wallet=50.0)
        await deduct_commission(order, db)
        await db.refresh(driver)
        await db.refresh(order)
        await engine.dispose()
        return driver, order

    driver, order = run(scenario())
    assert driver.wallet_balance == 0
    assert driver.current_debt == 150.0
    assert order.settlement_status == "pending"


def test_complete_delivery_is_atomic_and_idempotent():
    async def scenario():
        engine, db = await _session()
        _, driver, order = await _delivery_fixture(db)
        o1, changed1 = await complete_delivery(db, order.id, actor_id=driver.id, method="test")
        o2, changed2 = await complete_delivery(db, order.id, actor_id=driver.id, method="test")
        await db.refresh(driver)
        count = await _commission_tx_count(db, order.id)
        await engine.dispose()
        return o1, changed1, changed2, driver.wallet_balance, count

    order, changed1, changed2, balance, count = run(scenario())
    assert changed1 is True and changed2 is False
    assert order.status == "delivered" and order.commission_deducted
    assert order.delivery_verified_at is not None
    assert order.timeline_events[-1]["status"] == "delivered"
    assert balance == 800.0 and count == 1


def test_complete_delivery_rejects_illegal_transition():
    async def scenario():
        engine, db = await _session()
        _, driver, order = await _delivery_fixture(db, status="pending")
        order_id, driver_id = order.id, driver.id
        status_code = None
        try:
            await complete_delivery(db, order_id, actor_id=driver_id, method="test")
        except HTTPException as e:
            status_code = e.status_code
        await db.rollback()
        count = await _commission_tx_count(db, order_id)
        await engine.dispose()
        return status_code, count

    status_code, count = run(scenario())
    assert status_code == 409
    assert count == 0


# ── State machine ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("current,new,ok", [
    ("pending", "dispatched", True),
    ("dispatched", "in_transit", True),
    ("matched", "in_transit", True),
    ("in_transit", "delivered", True),
    ("delivered", "completed", True),
    ("delivered", "pending", False),
    ("delivered", "delivered", False),
    ("in_transit", "cancelled", False),
    ("cancelled", "matched", False),
    ("completed", "cancelled", False),
])
def test_transitions(current, new, ok):
    assert order_state.can_transition(current, new) is ok


def test_unknown_status_is_400():
    with pytest.raises(HTTPException) as exc:
        order_state.assert_transition("pending", "teleported")
    assert exc.value.status_code == 400


# ── P0-1: role escalation ───────────────────────────────────────────────────

def test_switch_role_refuses_admin_but_allows_self_service():
    from routers.auth import switch_role
    from schemas import RoleSwitchRequest

    async def scenario():
        engine, db = await _session()
        user = _user()
        db.add(user)
        await db.commit()
        with pytest.raises(HTTPException) as exc:
            await switch_role(RoleSwitchRequest(role="admin"), user, db)
        ok = await switch_role(RoleSwitchRequest(role="driver"), user, db)
        await engine.dispose()
        return exc.value.status_code, ok

    status, ok = run(scenario())
    assert status == 403
    assert "driver" in ok.roles and "admin" not in ok.roles and ok.active_role == "driver"
