"""
Expanding-radius driver search (100 m → 500 m → 1 km → 5 km) and multi-select vehicle types.

Run:  python -m pytest tests/test_radius_search.py -q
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
from models import User, Asset, Order, OrderOffer  # noqa: E402
import dependencies  # noqa: E402
import services.matching as matching  # noqa: E402
from services.matching import search_drivers, radius_tiers, bounding_box  # noqa: E402
from services.shipment_service import normalize_vehicle_types  # noqa: E402
from services.vehicle_class import compatible_types_for  # noqa: E402

PICKUP = (6.4531, 3.3958)          # Lagos Marina


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def fake_city(lat, lng, typed=None):
        return {"lagos"}, "Lagos"

    async def noop(*a, **kw):
        return None
    monkeypatch.setattr(matching, "match_city_keys", fake_city)
    monkeypatch.setattr(dependencies, "notify_user", noop)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


def _north(metres: float) -> tuple[float, float]:
    return PICKUP[0] + metres / 111_320.0, PICKUP[1]


async def _driver(db, metres, vehicle="motorcycle", rating=4.0, city_key="lagos", **kw):
    uid = str(uuid.uuid4())
    lat, lng = _north(metres)
    fields = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name=f"{vehicle}@{metres}m",
                  phone="0800" + uid[:6], roles=["driver"], active_role="driver", verification_status="verified",
                  driver_onboarding_complete=True, driver_status="online", current_lat=lat, current_lng=lng,
                  current_city_key=city_key, last_location_at=datetime.now(timezone.utc),
                  driver_type="independent", wallet_balance=5000, rating=rating)
    fields.update(kw)
    d = User(**fields)
    db.add(d)
    await db.flush()
    db.add(Asset(owner_id=uid, name=vehicle, asset_type=vehicle, status="available"))
    await db.commit()
    return d


def _names(res):
    return [d["full_name"] for d in res["drivers"]]


def test_default_rings_go_from_100m_to_50km():
    assert radius_tiers() == [0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 25.0, 50.0]
    assert radius_tiers(max_radius_km=1) == [0.1, 0.5, 1.0]
    lo_lat, hi_lat, lo_lng, hi_lng = bounding_box(*PICKUP, 50)
    assert round((hi_lat - lo_lat) * 111.32 / 2, 2) == 50.0 and hi_lng - lo_lng > hi_lat - lo_lat


def test_nearest_ring_wins():
    async def go():
        engine, db = await _db()
        await _driver(db, 80)
        await _driver(db, 300)
        await _driver(db, 800)
        res = await search_drivers(*PICKUP, db=db, limit=1)
        assert _names(res) == ["motorcycle@80m"] and res["radius_km"] == 0.1 and res["searched_km"] == [0.1]
        await engine.dispose()
    run(go())


def test_nothing_within_100m_expands_ring_by_ring_up_to_50km():
    async def go():
        engine, db = await _db()
        await _driver(db, 30000)
        res = await search_drivers(*PICKUP, db=db, limit=1)
        assert _names(res) == ["motorcycle@30000m"] and res["radius_km"] == 50.0
        assert res["searched_km"] == [0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 25.0, 50.0]
        await _driver(db, 3000)
        res = await search_drivers(*PICKUP, db=db, limit=1)
        assert _names(res) == ["motorcycle@3000m"] and res["radius_km"] == 5.0
        assert res["searched_km"] == [0.1, 0.5, 1.0, 2.0, 5.0]

        await _driver(db, 300)
        res = await search_drivers(*PICKUP, db=db, limit=1)
        assert _names(res) == ["motorcycle@300m"] and res["radius_km"] == 0.5 and res["searched_km"] == [0.1, 0.5]

        await _driver(db, 700)
        res = await search_drivers(*PICKUP, db=db, limit=2)   # two slots: 500 m holds one → 1 km
        assert _names(res) == ["motorcycle@300m", "motorcycle@700m"] and res["radius_km"] == 1.0
        await engine.dispose()
    run(go())


def test_nobody_beyond_50km_is_matched():
    async def go():
        engine, db = await _db()
        await _driver(db, 60000)
        res = await search_drivers(*PICKUP, db=db, limit=3)
        assert res["drivers"] == [] and res["radius_km"] is None
        assert res["searched_km"] == [0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 25.0, 50.0]
        await engine.dispose()
    run(go())


def test_fills_slots_nearest_ring_first_then_score_within_a_ring():
    async def go():
        engine, db = await _db()
        await _driver(db, 80, rating=1.0)          # 100 m ring
        await _driver(db, 200, rating=0.0)         # 500 m ring, closer but unrated
        await _driver(db, 450, rating=5.0)         # 500 m ring, further but top rated
        res = await search_drivers(*PICKUP, db=db, limit=3)
        assert _names(res) == ["motorcycle@80m", "motorcycle@450m", "motorcycle@200m"]
        assert [d["search_ring_km"] for d in res["drivers"]] == [0.1, 0.5, 0.5]
        assert res["drivers"][0]["distance_m"] == 80
        await engine.dispose()
    run(go())


def test_city_boundaries_do_not_hide_a_nearby_driver():
    async def go():
        engine, db = await _db()
        await _driver(db, 150, city_key="ikeja")   # reverse-geocoded into another "city"
        res = await search_drivers(*PICKUP, db=db, city_keys={"lagos"}, limit=1)
        assert _names(res) == ["motorcycle@150m"]
        await engine.dispose()
    run(go())


def test_multi_select_vehicle_types_match_any_of_them():
    async def go():
        engine, db = await _db()
        await _driver(db, 200, vehicle="tricycle")
        await _driver(db, 250, vehicle="van")
        await _driver(db, 300, vehicle="car")
        await _driver(db, 350, vehicle="bike")
        wanted = compatible_types_for(["tricycle", "van"])
        res = await search_drivers(*PICKUP, db=db, vehicle_types=wanted, limit=5)
        assert sorted(_names(res)) == ["tricycle@200m", "van@250m"]
        # motorcycle request is served by a 'bike' rider (synonyms)
        res = await search_drivers(*PICKUP, db=db, vehicle_types=compatible_types_for(["motorcycle"]), limit=5)
        assert _names(res) == ["bike@350m"]
        # no selection = any vehicle
        res = await search_drivers(*PICKUP, db=db, vehicle_types=compatible_types_for([]), limit=5)
        assert len(res["drivers"]) == 4
        await engine.dispose()
    run(go())


def test_stale_offline_unverified_and_poor_drivers_are_skipped():
    async def go():
        engine, db = await _db()
        await _driver(db, 50, last_location_at=datetime.now(timezone.utc) - timedelta(hours=2))
        await _driver(db, 60, driver_status="offline")
        await _driver(db, 70, verification_status="pending")
        poor = await _driver(db, 90)
        poor.wallet_balance = 0
        await db.commit()
        ok = await _driver(db, 400)
        res = await search_drivers(*PICKUP, db=db, limit=1, min_wallet_balance=100)
        assert [d["driver_id"] for d in res["drivers"]] == [ok.id] and res["radius_km"] == 0.5
        await engine.dispose()
    run(go())


def test_normalize_vehicle_types():
    assert normalize_vehicle_types("keke", ["okada", "van", "keke"]) == ["tricycle", "motorcycle", "van"]
    assert normalize_vehicle_types(None, "car, van") == ["car", "van"]
    assert normalize_vehicle_types(None, []) is None
    with pytest.raises(HTTPException) as e:
        normalize_vehicle_types(None, ["hovercraft"])
    assert e.value.status_code == 422


def test_fill_offers_uses_the_orders_vehicle_types_and_radius():
    async def go():
        engine, db = await _db()
        tri = await _driver(db, 120, vehicle="tricycle")
        van = await _driver(db, 600, vehicle="van")
        await _driver(db, 90, vehicle="car")        # nearest, but not wanted
        await _driver(db, 70000, vehicle="van")     # wanted, but beyond 50 km
        merchant = User(id=str(uuid.uuid4()), email="m@t.local", password_hash="x", full_name="M",
                        phone="0801", roles=["merchant"], active_role="merchant")
        db.add(merchant)
        order = Order(id=str(uuid.uuid4()), tracking_code="SQ-RAD1", merchant_id=merchant.id,
                      order_type="delivery", status="pending", delivery_fee=3000,
                      pickup_lat=PICKUP[0], pickup_lng=PICKUP[1], pickup_city="Lagos",
                      vehicle_type="tricycle", vehicle_types=["tricycle", "van"])
        db.add(order)
        await db.commit()
        out = await matching.fill_offers(order, db, notify=False)
        assert [d["driver_id"] for d in out["new"]] == [tri.id, van.id]
        assert out["radius_km"] == 1.0
        offers = (await db.execute(select(OrderOffer).where(OrderOffer.order_id == order.id))).scalars().all()
        assert {o.driver_id for o in offers} == {tri.id, van.id}
        await engine.dispose()
    run(go())
