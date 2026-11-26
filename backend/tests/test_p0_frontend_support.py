"""
A0 frontend-support endpoint tests (in-memory SQLite, no network).

Run:  python -m pytest tests/test_p0_frontend_support.py -q
"""
import asyncio
import pathlib
import sys
import types
import uuid
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, Order, OrderOffer, DriverTrip, OrderLocation, WalletTransaction  # noqa: E402
from routers import handover, tracking  # noqa: E402
import routers.drivers as drivers_router  # noqa: E402
import routers.orders as orders_router  # noqa: E402
import routers.wallet as wallet_router  # noqa: E402
from schemas import JobActionRequest  # noqa: E402

NOTIFIED = []


async def _fake_notify(user_id, title, message, link, db, *a, **kw):
    NOTIFIED.append((user_id, title))


async def _fake_fill_offers(order, db, *a, **kw):
    return {"new": [], "active_count": 0}


drivers_router.notify_user = _fake_notify
drivers_router.fill_offers = _fake_fill_offers


def run(coro):
    return asyncio.run(coro)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@test.local", password_hash="x", full_name="Ada Obi", phone="0800",
             roles=["merchant"], active_role="merchant", wallet_balance=0, current_debt=0,
             max_debt_allowed=0, min_wallet_balance=0)
    d.update(kw)
    return User(**d)


async def _world(status="matched", accepted=True, pickup_verified=False):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    merchant = _user()
    driver = _user(roles=["driver"], active_role="driver", driver_status="busy",
                   vehicle_type="motorcycle", vehicle_make="Honda", vehicle_model_name="Ace")
    stranger = _user()
    db.add_all([merchant, driver, stranger])
    await db.flush()
    now = datetime.now(timezone.utc)
    order = Order(id=str(uuid.uuid4()), tracking_code="STQ-FE000001", merchant_id=merchant.id,
                  assigned_driver_id=driver.id, order_type="delivery", status=status,
                  delivery_fee=5000.0, job_accepted_at=now if accepted else None,
                  pickup_verified=pickup_verified, pickup_city="Ikeja", pickup_state="Lagos",
                  delivery_city="Lekki", delivery_state="Lagos",
                  pickup_address="12 Secret St", delivery_address="9 Private Ave")
    db.add(order)
    await db.flush()
    db.add(OrderOffer(order_id=order.id, driver_id=driver.id, status="accepted"))
    db.add(DriverTrip(order_id=order.id, driver_id=driver.id, status="started"))
    await db.commit()
    return engine, db, merchant, driver, stranger, order


# ── /api/config/public ────────────────────────────────────────────────────────

def test_public_config_exposes_flags():
    res = run(handover.public_config())
    assert {"require_delivery_code", "delivery_code_ttl_hours", "delivery_code_max_attempts",
            "features", "vehicles"} <= set(res)
    assert isinstance(res["require_delivery_code"], bool)
    assert {"providers", "storage", "fleet", "iot", "storage_listings"} <= set(res["features"])
    assert "tricycle" in res["vehicles"]["vehicle_types"]


# ── /api/orders/{id}/handover ─────────────────────────────────────────────────

def test_handover_state_role_flags_and_non_party_403():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world(status="matched")
        as_driver = await handover.get_handover_state(order.id, driver, db)
        as_merchant = await handover.get_handover_state(order.id, merchant, db)
        try:
            await handover.get_handover_state(order.id, stranger, db)
            denied = None
        except HTTPException as e:
            denied = e.status_code
        await engine.dispose()
        return as_driver, as_merchant, denied

    d, m, denied = run(scenario())
    assert d["viewer_role"] == "driver" and d["can_declare_pickup"] and d["can_release"]
    assert not d["can_view_code"] and not d["can_confirm_pickup"]
    assert m["viewer_role"] == "merchant" and m["can_view_code"] and m["can_reissue_code"]
    assert not m["can_confirm_pickup"]  # driver hasn't declared a count yet
    assert "code" not in d and "code" not in m
    assert denied == 403


def test_handover_awaiting_vendor_confirmation_after_driver_count():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world(status="matched")
        await handover.driver_pickup(order.id, handover.PickupCountRequest(item_count=2), driver, db)
        m = await handover.get_handover_state(order.id, merchant, db)
        await engine.dispose()
        return m

    m = run(scenario())
    assert m["awaiting_vendor_confirmation"] and m["can_confirm_pickup"]
    assert m["pickup_driver_item_count"] == 2


# ── /api/driver/jobs/{id}/release ─────────────────────────────────────────────

def test_release_returns_order_to_pool():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world(status="matched")
        NOTIFIED.clear()
        res = await drivers_router.release_job(order.id, JobActionRequest(reason="flat tyre"), driver, db)
        await db.refresh(order)
        offer = (await db.execute(select(OrderOffer))).scalar_one()
        trip = (await db.execute(select(DriverTrip))).scalar_one()
        await engine.dispose()
        return res, order, offer, trip, driver

    res, order, offer, trip, driver = run(scenario())
    assert res["message"] == "Job released"
    assert order.status == "pending" and order.assigned_driver_id is None and order.job_accepted_at is None
    assert offer.status == "released" and offer.reason == "flat tyre"
    assert trip.status == "cancelled" and trip.cancel_reason == "flat tyre"
    assert driver.driver_status == "online"
    assert NOTIFIED and NOTIFIED[0][0] == order.merchant_id


def test_release_refused_after_pickup():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world(status="in_transit", pickup_verified=True)
        try:
            await drivers_router.release_job(order.id, JobActionRequest(), driver, db)
        except HTTPException as e:
            return e.status_code
        finally:
            await engine.dispose()

    assert run(scenario()) == 409


def test_release_refused_for_other_driver():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world(status="matched")
        other = _user(roles=["driver"], active_role="driver")
        db.add(other)
        await db.commit()
        try:
            await drivers_router.release_job(order.id, JobActionRequest(), other, db)
        except HTTPException as e:
            return e.status_code
        finally:
            await engine.dispose()

    assert run(scenario()) == 403


# ── /api/track/{code} ─────────────────────────────────────────────────────────

def test_public_track_shape_has_no_addresses():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world(status="in_transit", pickup_verified=True)
        db.add(OrderLocation(order_id=order.id, lat=6.5, lng=3.3, distance_to_destination=4.26,
                             phase="approaching", eta_minutes=12))
        await db.commit()
        res = await orders_router.track_order(order.tracking_code, db)
        await engine.dispose()
        return res

    res = run(scenario())
    # Near real-time: in transit and approaching the drop-off → 15s
    assert res["phase"] == "close" and res["poll_interval"] == 15
    assert res["distance_km"] == 4.3 and res["eta_minutes"] == 12
    assert res["asset"] == {"driver_name": "Ada", "name": "Honda Ace", "type": "motorcycle"}
    assert res["pickup_city"] == "Ikeja" and res["pickup_verified"] is True
    flat = repr(res)
    assert "Secret" not in flat and "Private" not in flat and "0800" not in flat


# ── /api/track/{id}/location ──────────────────────────────────────────────────

def test_location_update_only_by_assigned_driver():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world(status="in_transit")
        try:
            await tracking.update_location(order.id, 6.5, 3.3, None, None, merchant, db)
        except HTTPException as e:
            return e.status_code
        finally:
            await engine.dispose()

    assert run(scenario()) == 403


# ── /api/wallet ───────────────────────────────────────────────────────────────

def test_wallet_get_returns_ui_fields():
    async def scenario():
        engine, db, merchant, driver, stranger, order = await _world()
        merchant.wallet_balance = 3000
        merchant.min_wallet_balance = 1000
        merchant.bank_account_number = "0123456789"
        merchant.bank_code = "058"
        merchant.bank_name = "GTBank"
        db.add(WalletTransaction(user_id=merchant.id, transaction_type="topup", amount=3000,
                                 balance_before=0, balance_after=3000, reference="ref1"))
        await db.commit()
        res = await wallet_router.get_wallet(merchant, db)
        await engine.dispose()
        return res

    res = run(scenario())
    assert res["available_balance"] == 2000
    assert res["debt_blocked"] is False and res["dva_details"] is None
    assert res["bank_details"]["bank_code"] == "058"
    assert res["transactions"][0]["reference"] == "ref1"


def test_bank_list_cached_and_503_when_unavailable(monkeypatch):
    calls = {"n": 0}

    class FakeResp:
        def __init__(self, data):
            self._d = data

        def json(self):
            return self._d

    def make_client(data):
        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def get(self, *a, **kw):
                calls["n"] += 1
                return FakeResp(data)
        return FakeClient

    wallet_router._BANKS_CACHE.update(at=None, banks=[])
    monkeypatch.setattr(wallet_router, "httpx", types.SimpleNamespace(AsyncClient=make_client({})))
    with pytest.raises(HTTPException) as exc:
        run(wallet_router.list_banks(None))
    assert exc.value.status_code == 503

    banks = {"data": [{"name": "GTBank", "code": "058", "active": True},
                      {"name": "Dead Bank", "code": "999", "active": False}]}
    monkeypatch.setattr(wallet_router, "httpx", types.SimpleNamespace(AsyncClient=make_client(banks)))
    first = run(wallet_router.list_banks(None))
    second = run(wallet_router.list_banks(None))
    assert first == second == {"banks": [{"name": "GTBank", "code": "058"}]}
    assert calls["n"] == 2  # failed call + one successful fetch; second served from cache
    wallet_router._BANKS_CACHE.update(at=None, banks=[])
