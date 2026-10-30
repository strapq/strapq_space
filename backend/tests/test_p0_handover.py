"""
P0-5 delivery handover tests (in-memory SQLite, no network).

Run:  python -m pytest tests/test_p0_handover.py -q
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

import notifications  # noqa: E402
from database import Base  # noqa: E402
from models import User, Order, WalletTransaction, DeliveryCode  # noqa: E402
from routers import handover, qr  # noqa: E402
from services.delivery_codes import issue_codes_for_order, reveal_code  # noqa: E402

SENT_EMAILS = []


async def _fake_send_email(to_email, to_name, subject, html_body):
    SENT_EMAILS.append((to_email, subject, html_body))
    return True


notifications.send_email = _fake_send_email


def run(coro):
    return asyncio.run(coro)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@test.local", password_hash="x", full_name="T", phone="0800",
             roles=["merchant"], active_role="merchant", wallet_balance=0, current_debt=0, max_debt_allowed=0)
    d.update(kw)
    return User(**d)


async def _world(status="in_transit", recipient_email=None):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    merchant = _user()
    driver = _user(roles=["driver"], active_role="driver", wallet_balance=1000.0)
    db.add_all([merchant, driver])
    await db.flush()
    order = Order(id=str(uuid.uuid4()), tracking_code="STQ-TEST0001", merchant_id=merchant.id,
                  assigned_driver_id=driver.id, order_type="delivery", status=status,
                  delivery_fee=10000.0, recipient_email=recipient_email)
    db.add(order)
    await db.commit()
    return engine, db, merchant, driver, order


async def _code_for(db, order, merchant):
    res = await handover.get_delivery_code(order.id, merchant, db)
    return res["code"]


def test_full_code_delivery_charges_commission_once():
    async def scenario():
        engine, db, merchant, driver, order = await _world(recipient_email="buyer@example.com")
        code = await _code_for(db, order, merchant)
        res = await handover.deliver_with_code(order.id, handover.DeliverWithCodeRequest(code=code), driver, db)
        again = await handover.deliver_with_code(order.id, handover.DeliverWithCodeRequest(code=code), driver, db)
        n_tx = (await db.execute(select(func.count()).select_from(WalletTransaction))).scalar_one()
        codes = (await db.execute(select(DeliveryCode).where(DeliveryCode.order_id == order.id))).scalars().all()
        await engine.dispose()
        return res, again, n_tx, codes

    SENT_EMAILS.clear()
    res, again, n_tx, codes = run(scenario())
    assert res["status"] == "delivered"
    assert again["message"] == "Already delivered"
    assert n_tx == 1
    # one code for the merchant account + one for the email-only buyer; one used, other revoked
    assert len(codes) == 2
    assert sum(1 for c in codes if c.used_at) == 1 and sum(1 for c in codes if c.revoked_at) == 1
    assert any(e[0] == "buyer@example.com" for e in SENT_EMAILS)


def test_code_is_stored_hashed_not_plain():
    async def scenario():
        engine, db, merchant, driver, order = await _world()
        issued = await issue_codes_for_order(db, order)
        await db.commit()
        dc, plain = issued[0]
        await engine.dispose()
        return dc, plain

    dc, plain = run(scenario())
    assert plain not in dc.code_hash and plain not in dc.code_encrypted
    assert len(dc.code_hash) == 64
    assert reveal_code(dc) == plain


def test_driver_cannot_view_code():
    async def scenario():
        engine, db, merchant, driver, order = await _world()
        try:
            await handover.get_delivery_code(order.id, driver, db)
        except HTTPException as e:
            return e.status_code
        finally:
            await engine.dispose()

    assert run(scenario()) == 403


def test_lockout_after_five_wrong_attempts_then_reissue():
    async def scenario():
        engine, db, merchant, driver, order = await _world()
        code = await _code_for(db, order, merchant)
        wrong = "000000" if code != "000000" else "111111"
        statuses = []
        for _ in range(6):
            try:
                await handover.deliver_with_code(order.id, handover.DeliverWithCodeRequest(code=wrong), driver, db)
            except HTTPException as e:
                statuses.append(e.status_code)
        # even the right code is refused while locked
        try:
            await handover.deliver_with_code(order.id, handover.DeliverWithCodeRequest(code=code), driver, db)
        except HTTPException as e:
            statuses.append(e.status_code)
        await handover.reissue_delivery_code(order.id, merchant, db)
        new_code = await _code_for(db, order, merchant)
        res = await handover.deliver_with_code(order.id, handover.DeliverWithCodeRequest(code=new_code), driver, db)
        await engine.dispose()
        return statuses, res

    statuses, res = run(scenario())
    assert statuses[:4] == [400, 400, 400, 400]
    assert statuses[4] == 423          # 5th wrong attempt locks
    assert statuses[5] == 423 and statuses[6] == 423
    assert res["status"] == "delivered"


def test_pickup_handover_count_must_match_and_moves_to_in_transit():
    async def scenario():
        engine, db, merchant, driver, order = await _world(status="matched")
        await handover.driver_pickup(order.id, handover.PickupCountRequest(item_count=3), driver, db)
        mismatch = None
        try:
            await handover.vendor_confirm_pickup(order.id, handover.PickupCountRequest(item_count=2), merchant, db)
        except HTTPException as e:
            mismatch = e.status_code
        res = await handover.vendor_confirm_pickup(order.id, handover.PickupCountRequest(item_count=3), merchant, db)
        n_codes = (await db.execute(select(func.count()).select_from(DeliveryCode))).scalar_one()
        await db.refresh(order)
        await engine.dispose()
        return mismatch, res, order, n_codes

    mismatch, res, order, n_codes = run(scenario())
    assert mismatch == 409
    assert res["status"] == "in_transit"
    assert order.pickup_verified and order.pickup_item_count == 3
    assert n_codes == 1  # recipient code issued before the goods leave


def test_only_assigned_driver_can_deliver():
    async def scenario():
        engine, db, merchant, driver, order = await _world()
        code = await _code_for(db, order, merchant)
        try:
            await handover.deliver_with_code(order.id, handover.DeliverWithCodeRequest(code=code), merchant, db)
        except HTTPException as e:
            return e.status_code
        finally:
            await engine.dispose()

    assert run(scenario()) == 403


def test_qr_endpoints_are_retired():
    with pytest.raises(HTTPException) as exc:
        run(qr.verify_qr_code("any", None))
    assert exc.value.status_code == 410
