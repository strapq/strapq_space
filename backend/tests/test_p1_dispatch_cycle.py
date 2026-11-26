"""
P1-4 dispatch cycle tests: stale offer expiry + re-dispatch of open delivery orders,
and the secret-protected scheduler endpoint. In-memory SQLite, no network.

Run:  python -m pytest tests/test_p1_dispatch_cycle.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timezone, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, Order, OrderOffer  # noqa: E402
import services.dispatch_cycle as cycle  # noqa: E402
import routers.scheduler as scheduler_router  # noqa: E402

TTL = 300


def run(coro):
    return asyncio.run(coro)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@test.local", password_hash="x", full_name="Test User", phone="0800",
             roles=["merchant"], active_role="merchant", wallet_balance=0)
    d.update(kw)
    return User(**d)


def _order(merchant_id, **kw) -> Order:
    oid = str(uuid.uuid4())
    d = dict(id=oid, tracking_code=f"STQ-{oid[:8]}", merchant_id=merchant_id, order_type="delivery",
             status="pending", pickup_lat=6.52, pickup_lng=3.37, pickup_city="Lagos",
             delivery_fee=2500.0, created_at=datetime.now(timezone.utc), auto_dispatch=True)
    d.update(kw)
    return Order(**d)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


# ── expiry ──

def test_expires_only_stale_unanswered_offers():
    async def go():
        engine, db = await _db()
        now = datetime.now(timezone.utc)
        merchant = _user()
        d1, d2, d3 = (_user(roles=["driver"], active_role="driver") for _ in range(3))
        db.add_all([merchant, d1, d2, d3])
        order = _order(merchant.id, status="dispatched")
        db.add(order)
        await db.flush()
        stale = OrderOffer(order_id=order.id, driver_id=d1.id, status="offered", offered_at=now - timedelta(seconds=TTL + 60))
        fresh = OrderOffer(order_id=order.id, driver_id=d2.id, status="offered", offered_at=now - timedelta(seconds=30))
        old_rejected = OrderOffer(order_id=order.id, driver_id=d3.id, status="rejected", offered_at=now - timedelta(hours=1))
        db.add_all([stale, fresh, old_rejected])
        await db.commit()

        res = await cycle.expire_stale_offers(db, TTL, now=now)

        assert res["expired"] == 1
        assert res["order_ids"] == {order.id}
        await db.refresh(stale); await db.refresh(fresh); await db.refresh(old_rejected)
        assert (stale.status, stale.reason) == ("expired", "timeout")
        assert stale.responded_at is not None
        assert fresh.status == "offered"
        assert old_rejected.status == "rejected"
        await db.close(); await engine.dispose()
    run(go())


def test_expiry_is_idempotent():
    async def go():
        engine, db = await _db()
        now = datetime.now(timezone.utc)
        merchant, driver = _user(), _user(roles=["driver"], active_role="driver")
        db.add_all([merchant, driver])
        order = _order(merchant.id, status="dispatched")
        db.add(order)
        await db.flush()
        db.add(OrderOffer(order_id=order.id, driver_id=driver.id, status="offered", offered_at=now - timedelta(hours=1)))
        await db.commit()

        assert (await cycle.expire_stale_offers(db, TTL, now=now))["expired"] == 1
        assert (await cycle.expire_stale_offers(db, TTL, now=now))["expired"] == 0
        await db.close(); await engine.dispose()
    run(go())


# ── re-dispatch selection ──

def test_cycle_refills_only_open_delivery_orders(monkeypatch):
    async def go():
        engine, db = await _db()
        now = datetime.now(timezone.utc)
        merchant, driver = _user(), _user(roles=["driver"], active_role="driver")
        db.add_all([merchant, driver])
        await db.flush()

        open_pending = _order(merchant.id)
        open_dispatched = _order(merchant.id, status="dispatched")
        accepted = _order(merchant.id, status="in_transit", job_accepted_at=now, assigned_driver_id=driver.id)
        storage = _order(merchant.id, order_type="storage")
        cancelled = _order(merchant.id, status="cancelled")
        no_coords = _order(merchant.id, pickup_lat=None, pickup_lng=None)
        too_old = _order(merchant.id, created_at=now - timedelta(hours=48))
        db.add_all([open_pending, open_dispatched, accepted, storage, cancelled, no_coords, too_old])
        await db.commit()

        called = []

        async def fake_fill(order, session, *a, **kw):
            called.append(order.id)
            return {"new": [{"driver_id": "x"}] if order.id == open_pending.id else [], "active_count": 1, "city": "Lagos"}

        monkeypatch.setattr(cycle, "fill_offers", fake_fill)
        summary = await cycle.run_dispatch_cycle(db, ttl_seconds=TTL, max_age_hours=24, batch_limit=100, now=now)

        assert set(called) == {open_pending.id, open_dispatched.id}
        assert summary["orders_checked"] == 2
        assert summary["orders_topped_up"] == 1
        assert summary["new_offers"] == 1
        assert summary["failures"] == 0
        await db.close(); await engine.dispose()
    run(go())


def test_one_failing_order_does_not_stop_the_cycle(monkeypatch):
    async def go():
        engine, db = await _db()
        merchant = _user()
        db.add(merchant)
        await db.flush()
        first, second = _order(merchant.id), _order(merchant.id)
        first.created_at = datetime.now(timezone.utc) - timedelta(minutes=5)  # processed first
        db.add_all([first, second])
        await db.commit()
        failing_id = first.id

        async def flaky_fill(order, session, *a, **kw):
            if order.id == failing_id:
                raise RuntimeError("geocoder down")
            return {"new": [{"driver_id": "y"}], "active_count": 1, "city": "Lagos"}

        monkeypatch.setattr(cycle, "fill_offers", flaky_fill)
        summary = await cycle.run_dispatch_cycle(db, ttl_seconds=TTL, max_age_hours=24, batch_limit=100)

        assert summary["failures"] == 1
        assert summary["orders_topped_up"] == 1
        await db.close(); await engine.dispose()
    run(go())


# ── scheduler endpoint auth ──

def test_endpoint_disabled_without_secret(monkeypatch):
    monkeypatch.setattr(scheduler_router, "SCHEDULER_SECRET", "")
    with pytest.raises(HTTPException) as e:
        run(scheduler_router.dispatch_cycle(x_scheduler_secret="anything", db=None))
    assert e.value.status_code == 503


def test_endpoint_rejects_wrong_or_missing_secret(monkeypatch):
    monkeypatch.setattr(scheduler_router, "SCHEDULER_SECRET", "s3cret")
    for bad in (None, "", "wrong"):
        with pytest.raises(HTTPException) as e:
            run(scheduler_router.dispatch_cycle(x_scheduler_secret=bad, db=None))
        assert e.value.status_code == 401


def test_endpoint_runs_cycle_with_valid_secret(monkeypatch):
    monkeypatch.setattr(scheduler_router, "SCHEDULER_SECRET", "s3cret")

    async def fake_cycle(db, **kw):
        return {"expired_offers": 2, "new_offers": 1, **kw}

    monkeypatch.setattr(scheduler_router, "run_dispatch_cycle", fake_cycle)
    res = run(scheduler_router.dispatch_cycle(x_scheduler_secret="s3cret", db=None))
    assert res["expired_offers"] == 2
    assert res["ttl_seconds"] == scheduler_router.OFFER_TTL_SECONDS
