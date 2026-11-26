"""C0d — schedule bookings are paid from wallet, held, refunded or paid out.

Run: pytest tests/test_c0d_schedule_payments.py
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from database import Base  # noqa: E402
from models import User, DeliverySchedule, ScheduleBooking, WalletTransaction  # noqa: E402
from schemas import ScheduleCreateRequest, ScheduleBookRequest  # noqa: E402
import routers.schedules as schedules  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="U", phone="0800",
             roles=["merchant"], active_role="merchant", wallet_balance=0, business_name="Biz")
    d.update(kw)
    return User(**d)


async def _setup(buyer_balance=10000, days_ahead=0):
    """Provider with a ₦1500/slot schedule that runs on (today + days_ahead)."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    prov = _user(roles=["provider"], active_role="provider", business_name="Swift")
    buyer = _user(wallet_balance=buyer_balance)
    db.add_all([prov, buyer])
    await db.commit()
    day = schedules._today() + timedelta(days=days_ahead)
    body = ScheduleCreateRequest(
        route_name="Ikeja → Lekki", origin_city="Ikeja", origin_state="Lagos",
        destination_city="Lekki", destination_state="Lagos", departure_time="08:00",
        schedule_type="recurring", days_of_week=[day.isoweekday()], total_slots=10,
        price_per_slot=1500, vehicle_type="tricycle")
    s = DeliverySchedule(provider_id=prov.id, is_active=True, **schedules._clean_schedule(body))
    db.add(s)
    await db.commit()
    return engine, db, prov, buyer, s, day


async def _book(db, s, buyer, day, slots=3):
    return await schedules.book_schedule(
        s.id, ScheduleBookRequest(departure_date=day.isoformat(), slots_booked=slots), user=buyer, db=db)


async def _txs(db, user_id):
    return (await db.execute(select(WalletTransaction).where(WalletTransaction.user_id == user_id))).scalars().all()


def test_booking_needs_enough_wallet_balance():
    async def go():
        engine, db, prov, buyer, s, day = await _setup(buyer_balance=1000)
        with pytest.raises(HTTPException) as e:
            await _book(db, s, buyer, day)
        assert e.value.status_code == 402 and "Top up" in e.value.detail
        assert (await db.execute(select(ScheduleBooking))).scalars().all() == []
        await engine.dispose()
    run(go())


def test_booking_debits_wallet_and_cancel_refunds_once():
    async def go():
        engine, db, prov, buyer, s, day = await _setup()
        ok = await _book(db, s, buyer, day)
        assert ok["wallet_balance"] == 5500
        bid = ok["booking"]["id"]
        [debit] = await _txs(db, buyer.id)
        assert debit.transaction_type == "schedule_booking" and debit.amount == -4500

        out = await schedules.cancel_schedule_booking(bid, user=buyer, db=db)
        assert out["refunded"] == 4500
        await db.refresh(buyer)
        assert buyer.wallet_balance == 10000
        # A second cancel is rejected, and the ledger never double-refunds
        with pytest.raises(HTTPException):
            await schedules.cancel_schedule_booking(bid, user=buyer, db=db)
        booking = await db.get(ScheduleBooking, bid)
        assert await schedules._refund_booking(db, booking, "again") == 0.0
        assert len([t for t in await _txs(db, buyer.id) if t.transaction_type == "schedule_refund"]) == 1
        # Seats are released
        assert await schedules._seats_left(db, s, day) == 10
        await engine.dispose()
    run(go())


def test_carrier_reject_refunds_and_only_carrier_can_act():
    async def go():
        engine, db, prov, buyer, s, day = await _setup()
        bid = (await _book(db, s, buyer, day))["booking"]["id"]
        with pytest.raises(HTTPException) as e:
            await schedules.reject_schedule_booking(bid, user=buyer, db=db)
        assert e.value.status_code == 403
        out = await schedules.reject_schedule_booking(bid, user=prov, db=db)
        assert out["refunded"] == 4500
        await db.refresh(buyer)
        assert buyer.wallet_balance == 10000
        await engine.dispose()
    run(go())


def test_complete_pays_carrier_minus_commission_not_before_departure():
    async def go():
        engine, db, prov, buyer, s, day = await _setup(days_ahead=7)
        bid = (await _book(db, s, buyer, day))["booking"]["id"]
        with pytest.raises(HTTPException) as e:
            await schedules.complete_schedule_booking(bid, user=prov, db=db)
        assert "on or after" in e.value.detail

        booking = await db.get(ScheduleBooking, bid)
        booking.departure_date = schedules._today()
        await db.commit()
        out = await schedules.complete_schedule_booking(bid, user=prov, db=db)
        assert out["payout"] == 4410 and out["commission"] == 90
        await db.refresh(prov)
        assert prov.wallet_balance == 4410
        # Completed bookings can't be paid twice or refunded by the carrier
        with pytest.raises(HTTPException):
            await schedules.complete_schedule_booking(bid, user=prov, db=db)
        with pytest.raises(HTTPException):
            await schedules.reject_schedule_booking(bid, user=prov, db=db)

        manifest = await schedules.schedule_bookings_for_carrier(s.id, date=None, user=prov, db=db)
        assert manifest["bookings"][0]["status"] == "completed"
        assert manifest["bookings"][0]["customer_phone"] == "0800"
        await engine.dispose()
    run(go())


def test_deactivating_schedule_refunds_upcoming_bookings():
    async def go():
        engine, db, prov, buyer, s, day = await _setup(days_ahead=7)
        await _book(db, s, buyer, day, slots=2)
        out = await schedules.deactivate_schedule(s.id, user=prov, db=db)
        assert out["refunded_bookings"] == 1
        await db.refresh(buyer)
        assert buyer.wallet_balance == 10000
        await engine.dispose()
    run(go())
