"""
Launch fixes: optional item photos (image_url), the independent-driver wallet rule
(balance >= max(DRIVER_MIN_WALLET_BALANCE, 2% commission)) in accept + matching,
the ₦100 withdrawal reserve for independent drivers, and near real-time tracking
poll intervals. In-memory SQLite, no network.

Run:  python -m pytest tests/test_launch_fixes.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, Asset, Order, OrderLocation  # noqa: E402
from schemas import OrderCreate, LocationModel, ItemModel  # noqa: E402
import dependencies  # noqa: E402
import routers.geocoding as geocoding  # noqa: E402
import routers.wallet as wallet_router  # noqa: E402
import services.matching as matching  # noqa: E402
import services.shipment_service as shipments  # noqa: E402
from services.commission import check_wallet_for_job, required_wallet_balance  # noqa: E402
from services.driver_location import tracking_poll_seconds  # noqa: E402
from config import DRIVER_MIN_WALLET_BALANCE  # noqa: E402

LAGOS = (6.5244, 3.3792)
IKEJA = (6.6018, 3.3515)


def run(coro):
    return asyncio.run(coro)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="User " + uid[:4],
             phone="0800" + uid[:6], roles=["merchant"], active_role="merchant", wallet_balance=0,
             current_debt=0, max_debt_allowed=0, debt_blocked=False)
    d.update(kw)
    return User(**d)


def _driver(**kw) -> User:
    d = dict(roles=["driver"], active_role="driver", verification_status="verified",
             driver_onboarding_complete=True, driver_status="online",
             current_lat=LAGOS[0], current_lng=LAGOS[1], current_city_key="lagos",
             last_location_at=datetime.now(timezone.utc), driver_type="independent",
             wallet_type="dva_independent")
    d.update(kw)
    return _user(**d)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    book = {"marina": LAGOS, "ikeja": IKEJA}

    async def fake_geocode(address, city="", state="", country="Nigeria"):
        text = f"{address} {city}".lower()
        for word, (lat, lng) in book.items():
            if word in text:
                return {"lat": lat, "lng": lng, "display_name": text, "accuracy": "road"}
        return None

    async def fake_city(lat, lng, typed=None):
        return {"lagos"}, "Lagos"

    async def noop(*a, **kw):
        return None

    monkeypatch.setattr(geocoding, "geocode_address", fake_geocode)
    monkeypatch.setattr(matching, "match_city_keys", fake_city)
    monkeypatch.setattr(dependencies, "notify_user", noop)
    monkeypatch.setattr(shipments, "notify_user", noop)


def _delivery(**kw) -> OrderCreate:
    d = dict(order_type="delivery", items=[ItemModel(name="Box", quantity=1)],
             pickup_location=LocationModel(address="12 Marina", city="Lagos", state="Lagos"),
             delivery_location=LocationModel(address="5 Allen Ave Ikeja", city="Ikeja", state="Lagos"),
             offered_price=2500, recipient_phone="08031234567")
    d.update(kw)
    return OrderCreate(**d)


# ── 1. optional product image ───────────────────────────────────────────────

def test_item_image_url_validation():
    assert ItemModel(name="Box").image_url is None
    assert ItemModel(name="Box", image_url="  ").image_url is None
    url = "https://pub.r2.dev/u1/photos/abc.jpg"
    assert ItemModel(name="Box", image_url=f" {url} ").image_url == url
    assert ItemModel(name="Box", image_url="http://localhost:8001/api/files/public/u1/photos/a.png").image_url
    for bad in ("private:u1/nin/a.jpg", "javascript:alert(1)", "ftp://x/y.jpg", "https://x/" + "a" * 1000):
        with pytest.raises(ValidationError):
            ItemModel(name="Box", image_url=bad)


def test_image_url_persisted_on_order_items():
    async def go():
        engine, db = await _db()
        merchant = _user()
        db.add(merchant)
        await db.commit()
        url = "https://pub.r2.dev/u1/photos/shoe.jpg"
        order, _ = await shipments.create_shipment(
            db, merchant,
            _delivery(items=[ItemModel(name="Shoe", quantity=2, image_url=url), ItemModel(name="Bag")]),
            dispatch=False)
        fresh = await db.get(Order, order.id)
        assert fresh.items[0]["image_url"] == url and fresh.items[0]["name"] == "Shoe"
        assert fresh.items[1].get("image_url") is None
        await db.close(); await engine.dispose()
    run(go())


# ── 3. wallet rule: check_wallet_for_job ────────────────────────────────────

def _check(balance, fee, **kw):
    async def go():
        engine, db = await _db()
        d = _driver(wallet_balance=balance, **kw)
        db.add(d)
        await db.commit()
        res = await check_wallet_for_job(d, fee, db)
        await db.close(); await engine.dispose()
        return res
    return run(go())


def test_min_balance_constant_is_100():
    assert DRIVER_MIN_WALLET_BALANCE == 100
    assert required_wallet_balance(2500) == 100       # commission 50 < minimum
    assert required_wallet_balance(10000) == 200      # commission 200 > minimum
    assert required_wallet_balance(0) == 100


def test_balance_99_rejected():
    res = _check(99, 2500)
    assert res["allowed"] is False and res["commission"] == 50
    assert "₦100" in res["message"] and "Top up ₦1.00" in res["message"]
    assert res["required_balance"] == 100 and res["shortfall"] == 1


def test_balance_100_with_commission_50_ok():
    res = _check(100, 2500)
    assert res["allowed"] is True and res["commission"] == 50 and res["via_debt"] is False


def test_balance_150_with_commission_200_rejected():
    res = _check(150, 10000)
    assert res["allowed"] is False and res["commission"] == 200
    assert res["required_balance"] == 200 and "Top up ₦50.00" in res["message"]


def test_provider_debt_allowance_unchanged():
    # Providers (max_debt_allowed > 0) may still accept on debt
    res = _check(0, 2500, roles=["provider"], active_role="provider", driver_type=None,
                 wallet_type="dva_master", max_debt_allowed=2000)
    assert res["allowed"] is True and res["via_debt"] is True


def test_managed_driver_uses_company_wallet_debt_rules():
    async def go():
        engine, db = await _db()
        company = _user(roles=["provider"], active_role="provider", wallet_balance=0, max_debt_allowed=2000)
        db.add(company)
        await db.flush()
        d = _driver(wallet_balance=0, driver_type="managed", company_id=company.id, wallet_type="standard")
        db.add(d)
        await db.commit()
        res = await check_wallet_for_job(d, 2500, db)
        await db.close(); await engine.dispose()
        return res
    res = run(go())
    assert res["allowed"] is True and res["via_debt"] is True


# ── 3b. matching skips independent drivers who can't cover the rule ────────

def test_matching_skips_poor_independent_drivers():
    async def go():
        engine, db = await _db()
        merchant = _user()
        company = _user(roles=["provider"], active_role="provider", max_debt_allowed=2000)
        poor, rich = _driver(wallet_balance=99), _driver(wallet_balance=500)
        managed = _driver(wallet_balance=0, driver_type="managed", company_id=company.id, wallet_type="standard")
        db.add_all([merchant, company, poor, rich, managed])
        await db.flush()
        for d in (poor, rich, managed):
            db.add(Asset(owner_id=d.id, name="Bike", asset_type="bike", status="available"))
        await db.commit()

        everyone = await matching.find_eligible_drivers(*LAGOS, city_keys={"lagos"}, db=db)
        assert {d["driver_id"] for d in everyone} == {poor.id, rich.id, managed.id}
        filtered = await matching.find_eligible_drivers(*LAGOS, city_keys={"lagos"}, db=db,
                                                        min_wallet_balance=100)
        assert {d["driver_id"] for d in filtered} == {rich.id, managed.id}

        # fill_offers derives the requirement from the order's fee (₦2,500 → max(100, 50))
        order, result = await shipments.create_shipment(db, merchant, _delivery(), dispatch=True)
        assert {d["driver_id"] for d in result["new"]} == {rich.id, managed.id}
        await db.close(); await engine.dispose()
    run(go())


def test_matching_uses_commission_when_above_minimum():
    async def go():
        engine, db = await _db()
        merchant = _user()
        mid, rich = _driver(wallet_balance=150), _driver(wallet_balance=250)
        db.add_all([merchant, mid, rich])
        await db.flush()
        for d in (mid, rich):
            db.add(Asset(owner_id=d.id, name="Bike", asset_type="bike", status="available"))
        await db.commit()
        # ₦10,000 fee → commission ₦200 > ₦100 minimum
        order, result = await shipments.create_shipment(db, merchant, _delivery(offered_price=10000), dispatch=True)
        assert [d["driver_id"] for d in result["new"]] == [rich.id]
        await db.close(); await engine.dispose()
    run(go())


# ── 3c. withdrawal reserve for independent drivers is ₦100 ──────────────────

def test_wallet_reserve_uses_driver_minimum_for_independent_drivers():
    async def go():
        engine, db = await _db()
        legacy_driver = _driver(wallet_balance=400, min_wallet_balance=300)   # registered with ₦300
        merchant = _user(wallet_balance=3000, min_wallet_balance=1000)
        db.add_all([legacy_driver, merchant])
        await db.commit()
        d = await wallet_router.get_wallet(legacy_driver, db)
        m = await wallet_router.get_wallet(merchant, db)
        await db.close(); await engine.dispose()
        return d, m
    d, m = run(go())
    assert d["min_wallet_balance"] == 100 and d["available_balance"] == 300
    assert m["min_wallet_balance"] == 1000 and m["available_balance"] == 2000


# ── 4. near real-time tracking cadence ─────────────────────────────────────

def test_tracking_poll_seconds():
    o = Order(status="in_transit", pickup_lat=LAGOS[0], pickup_lng=LAGOS[1], pickup_verified=True)
    assert tracking_poll_seconds(o, None) == 25
    assert tracking_poll_seconds(o, OrderLocation(lat=6.6, lng=3.35, phase="nearby")) == 15
    assert tracking_poll_seconds(o, OrderLocation(lat=6.6, lng=3.35, phase="approaching")) == 15
    assert tracking_poll_seconds(o, OrderLocation(lat=7.5, lng=4.5, phase="en_route")) == 25
    assert tracking_poll_seconds(o, OrderLocation(lat=9.0, lng=7.4, phase="very_far")) == 25

    # Heading to pickup: near the pickup → 15s
    m = Order(status="matched", pickup_lat=LAGOS[0], pickup_lng=LAGOS[1], pickup_verified=False)
    assert tracking_poll_seconds(m, OrderLocation(lat=LAGOS[0] + 0.005, lng=LAGOS[1], phase="far")) == 15
    assert tracking_poll_seconds(m, OrderLocation(lat=7.5, lng=4.5, phase="far")) == 25

    for status in ("pending", "dispatched", "delivered", "cancelled"):
        assert tracking_poll_seconds(Order(status=status), None) == 30
