"""
State-first carrier coverage, tricycle vehicle type, and public schedules.
In-memory SQLite.

Run:  python -m pytest tests/test_c0c_state_coverage.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, LogisticsPartner, DeliverySchedule  # noqa: E402
from schemas import LogisticsPartnerCreate, ScheduleCreateRequest, ScheduleBookRequest  # noqa: E402
from services.coverage import (  # noqa: E402
    normalize_state, normalize_states, resolve_state, coverage_check, static_price,
)
from services.vehicle_class import VEHICLE_TYPES  # noqa: E402
import routers.partners as partners  # noqa: E402
import routers.schedules as schedules  # noqa: E402
import routers.business as business  # noqa: E402


def run(coro):
    return asyncio.run(coro)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="U",
             phone="0800", roles=["provider"], active_role="provider", wallet_balance=0,
             business_name="Swift Movers", business_slug=f"swift-{uid[:6]}",
             offers_transportation=True)
    d.update(kw)
    return User(**d)


def _p(states=(), zones=(), rates=None, name="Carrier"):
    return SimpleNamespace(business_name=name, coverage_states=list(states),
                           coverage_zones=list(zones), static_rates=rates or {})


# ── states ──

def test_normalize_state_aliases():
    assert normalize_state("lagos state") == "Lagos"
    assert normalize_state("Abuja") == "FCT"
    assert normalize_state("akwa-ibom") == "Akwa Ibom"
    assert normalize_state("Gotham") is None
    assert resolve_state(None, "Ikeja") == "Lagos"
    assert resolve_state(None, "Port Harcourt") == "Rivers"
    assert normalize_states(["oyo", "Lagos", "lagos"]) == ["Lagos", "Oyo"]
    with pytest.raises(ValueError):
        normalize_states(["Lagos", "Narnia"])


def test_schema_canonicalises_states():
    body = LogisticsPartnerCreate(coverage_states=["lagos", "abuja"])
    assert body.coverage_states == ["FCT", "Lagos"]
    with pytest.raises(Exception):
        LogisticsPartnerCreate(coverage_states=["Atlantis"])


def test_coverage_check_strict_and_lenient():
    p = _p(states=["Lagos", "Oyo"])
    assert coverage_check(p, pickup_city="Ikeja", delivery_city="Ibadan")[0]
    ok, reason = coverage_check(p, pickup_city="Ikeja", delivery_city="Abuja")
    assert not ok and "FCT" in reason
    # Unknown city: strict rejects, lenient lets merchant's explicit pick through
    assert not coverage_check(p, pickup_city="Ikeja", delivery_city="Smallville")[0]
    assert coverage_check(p, pickup_city="Ikeja", delivery_city="Smallville", strict=False)[0]


def test_city_route_overrides_states():
    p = _p(states=["Lagos"], zones=[{"origin_cities": ["Lagos"], "destination_cities": ["Abuja"]}])
    assert coverage_check(p, pickup_city="lagos", delivery_city="ABUJA")[0]
    # No states and no matching route → not covered
    assert not coverage_check(_p(zones=[{"origin_cities": ["Kano"], "destination_cities": ["Jos"]}]),
                              pickup_city="Lagos", delivery_city="Abuja", strict=False)[0]


def test_static_price_fallbacks():
    p = _p(rates={"Ikeja->Lekki": 1800, "Lagos->Oyo": 4000, "_intrastate": 2500, "_interstate": 9000})
    assert static_price(p, pickup_city="Ikeja", delivery_city="Lekki") == 1800       # city route
    assert static_price(p, pickup_city="Ikeja", delivery_city="Ibadan") == 4000      # state pair
    assert static_price(p, pickup_city="Yaba", delivery_city="Surulere") == 2500     # same state
    assert static_price(p, pickup_city="Ikeja", delivery_city="Abuja") == 9000       # interstate
    assert static_price(_p(), pickup_city="Ikeja", delivery_city="Abuja") == 2000    # default


def test_partner_create_requires_coverage_and_list_filters_by_route():
    async def go():
        engine, db = await _db()
        u = _user(offers_transportation=False)
        db.add(u)
        await db.commit()
        with pytest.raises(HTTPException) as e:
            await partners.register_logistics_partner(LogisticsPartnerCreate(), user=u, db=db)
        assert e.value.status_code == 400

        await partners.register_logistics_partner(
            LogisticsPartnerCreate(coverage_states=["Lagos", "Ogun"], pricing_model="static",
                                   static_rates={"_interstate": 6000}),
            user=u, db=db)

        hit = await partners.list_logistics_partners(
            city=None, state=None, pickup_city="Ikeja", pickup_state=None,
            delivery_city="Abeokuta", delivery_state=None, db=db)
        assert len(hit) == 1
        assert hit[0]["coverage_states"] == ["Lagos", "Ogun"]
        assert hit[0]["static_price"] == 6000

        miss = await partners.list_logistics_partners(
            city=None, state=None, pickup_city="Ikeja", pickup_state=None,
            delivery_city="Kano", delivery_state=None, db=db)
        assert miss == []

        by_state = await partners.list_logistics_partners(
            city=None, state="ogun state", pickup_city=None, pickup_state=None,
            delivery_city=None, delivery_state=None, db=db)
        assert len(by_state) == 1
        await engine.dispose()
    run(go())


# ── tricycle ──

def test_tricycle_is_a_vehicle_type_everywhere():
    from services.trust_tier import VEHICLE_TYPES as TIER_TYPES
    from services.matching import DELIVERY_ASSET_TYPES
    assert "tricycle" in VEHICLE_TYPES
    assert "tricycle" in TIER_TYPES
    assert "tricycle" in DELIVERY_ASSET_TYPES


# ── schedules ──

def _sched_body(**kw):
    d = dict(route_name="Lagos → Ibadan express", origin_city="Ikeja", origin_state="lagos",
             destination_city="Ibadan", destination_state="Oyo", departure_time="07:00",
             schedule_type="recurring", days_of_week=[1, 3, 5], total_slots=10,
             price_per_slot=1500, vehicle_type="Tricycle")
    d.update(kw)
    return ScheduleCreateRequest(**d)


def test_clean_schedule_validation():
    vals = schedules._clean_schedule(_sched_body())
    assert vals["vehicle_type"] == "tricycle"
    assert vals["origin_state"] == "Lagos"
    for bad in (dict(days_of_week=[]), dict(days_of_week=[9]), dict(vehicle_type="hovercraft"),
                dict(total_slots=0), dict(schedule_type="one_time", one_time_date=None),
                dict(schedule_type="weekly")):
        with pytest.raises(HTTPException):
            schedules._clean_schedule(_sched_body(**bad))


def test_runs_on_and_next_departure():
    s = DeliverySchedule(schedule_type="recurring", days_of_week=[1])   # Mondays
    monday = datetime(2026, 11, 2).date()
    assert schedules.runs_on(s, monday)
    assert not schedules.runs_on(s, monday + timedelta(days=1))
    assert schedules.next_departure(s, monday + timedelta(days=1)) == monday + timedelta(days=7)
    past = DeliverySchedule(schedule_type="one_time", one_time_date=monday)
    assert schedules.next_departure(past, monday + timedelta(days=1)) is None


def test_public_browse_state_match_date_filter_and_booking_rules():
    async def go():
        engine, db = await _db()
        prov, buyer = _user(), _user(roles=["merchant"], active_role="merchant", business_name="Buyer",
                                     wallet_balance=10000)
        db.add_all([prov, buyer])
        await db.commit()
        today = schedules._today()
        runs = today.isoweekday()
        off = (runs % 7) + 1                       # a weekday it doesn't run
        s = DeliverySchedule(provider_id=prov.id, is_active=True,
                             **schedules._clean_schedule(_sched_body(days_of_week=[runs])))
        db.add(s)
        await db.commit()

        # "Lagos" (state) finds the Ikeja-origin run; anonymous access
        out = await schedules.list_schedules(origin="Lagos", destination="oyo", date=None,
                                             vehicle_type=None, provider_id=None, page=1, limit=20, db=db)
        assert out["total"] == 1
        item = out["schedules"][0]
        assert item["next_departure"] == today.isoformat()
        assert item["available_slots"] == 10
        assert item["provider_name"] == "Swift Movers"

        off_day = today + timedelta(days=(off - runs) % 7)
        none = await schedules.list_schedules(origin=None, destination=None, date=off_day.isoformat(),
                                              vehicle_type=None, provider_id=None, page=1, limit=20, db=db)
        assert none["total"] == 0

        # Booking on a day it doesn't run / own schedule → 400
        with pytest.raises(HTTPException) as e:
            await schedules.book_schedule(s.id, ScheduleBookRequest(departure_date=off_day.isoformat()),
                                          user=buyer, db=db)
        assert e.value.status_code == 400 and "doesn't depart" in e.value.detail
        with pytest.raises(HTTPException):
            await schedules.book_schedule(s.id, ScheduleBookRequest(departure_date=today.isoformat()),
                                          user=prov, db=db)

        ok = await schedules.book_schedule(s.id, ScheduleBookRequest(departure_date=today.isoformat(),
                                                                     slots_booked=3), user=buyer, db=db)
        assert ok["booking"]["total_price"] == 4500
        again = await schedules.list_schedules(origin=None, destination=None, date=None,
                                               vehicle_type="tricycle", provider_id=None, page=1, limit=20, db=db)
        assert again["schedules"][0]["available_slots"] == 7
        await engine.dispose()
    run(go())


def test_business_page_with_multiple_listings_shows_states_and_schedules():
    async def go():
        engine, db = await _db()
        u = _user(active_role="merchant")          # schedules show regardless of active role
        db.add(u)
        db.add_all([
            LogisticsPartner(user_id=u.id, business_name="A", coverage_states=["Lagos"], coverage_zones=[]),
            LogisticsPartner(user_id=u.id, business_name="B", coverage_states=["Oyo", "Lagos"],
                             coverage_zones=[{"origin_cities": ["Lagos"], "destination_cities": ["Abuja"]}]),
        ])
        db.add(DeliverySchedule(provider_id=u.id, is_active=True,
                                **schedules._clean_schedule(_sched_body(days_of_week=[1, 2, 3, 4, 5, 6, 7]))))
        await db.commit()

        page = await business.get_business_page(u.business_slug, db=db)
        assert page["coverage_states"] == ["Lagos", "Oyo"]
        assert len(page["coverage_zones"]) == 1
        assert len(page["schedules"]) == 1 and page["schedules"][0]["next_departure"]
        await engine.dispose()
    run(go())
