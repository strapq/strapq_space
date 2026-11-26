"""
Launch Phase 1 tests: shared shipment service (coords, vehicle rules, stores,
feature flags), vehicle-aware matching, stores, bulk dispatch, /v1 shipments
(single + multi-vendor batch), unified driver location, provider gating.
In-memory SQLite, no network (geocoding / city lookup stubbed).

Run:  python -m pytest tests/test_launch_phase1.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, Asset, Order, OrderOffer, OrderLocation, Store  # noqa: E402
from schemas import OrderCreate, LocationModel, ItemModel, UserRegister  # noqa: E402
import dependencies  # noqa: E402
import routers.geocoding as geocoding  # noqa: E402
import services.matching as matching  # noqa: E402
import services.shipment_service as shipments  # noqa: E402
import services.stores as stores  # noqa: E402
from services.driver_location import record_driver_location, payout_for  # noqa: E402
from services.vehicle_class import compatible_types  # noqa: E402
import routers.commerce as commerce  # noqa: E402
import routers.v1.shipments as v1_shipments  # noqa: E402
from services.v1.auth import V1AuthContext  # noqa: E402
from schemas_v1.shipments import CreateShipmentRequest, CreateShipmentBatchRequest, StoreInput  # noqa: E402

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
             phone="0800" + uid[:6], roles=["merchant"], active_role="merchant", wallet_balance=0)
    d.update(kw)
    return User(**d)


def _driver(**kw) -> User:
    d = dict(roles=["driver"], active_role="driver", verification_status="verified",
             driver_onboarding_complete=True, driver_status="online",
             current_lat=LAGOS[0], current_lng=LAGOS[1], current_city_key="lagos",
             last_location_at=datetime.now(timezone.utc), driver_type="independent")
    d.update(kw)
    return _user(**d)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No network: fake geocoder, fixed pickup city, silent notifications."""
    book = {"marina": LAGOS, "ikeja": IKEJA, "lekki": (6.4698, 3.5852), "nigeria": (9.0820, 8.6753)}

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
    monkeypatch.setattr(v1_shipments, "match_city_keys", fake_city)
    monkeypatch.setattr(dependencies, "notify_user", noop)
    monkeypatch.setattr(shipments, "notify_user", noop)
    monkeypatch.setattr(v1_shipments, "fire_shipment_event", noop)


def _delivery(**kw) -> OrderCreate:
    d = dict(order_type="delivery", items=[ItemModel(name="Box", quantity=1)],
             pickup_location=LocationModel(address="12 Marina", city="Lagos", state="Lagos"),
             delivery_location=LocationModel(address="5 Allen Ave Ikeja", city="Ikeja", state="Lagos"),
             offered_price=2500, recipient_phone="08031234567")
    d.update(kw)
    return OrderCreate(**d)


# ── shipment service ──

def test_create_geocodes_and_prices_without_client_coordinates():
    async def go():
        engine, db = await _db()
        merchant = _user()
        db.add(merchant)
        await db.commit()
        order, result = await shipments.create_shipment(db, merchant, _delivery(), dispatch=False)
        assert (order.pickup_lat, order.pickup_lng) == LAGOS
        assert (order.delivery_lat, order.delivery_lng) == IKEJA
        assert order.delivery_fee == 2500 and order.source == "web" and result is None
        await db.close(); await engine.dispose()
    run(go())


def test_rejects_unlocatable_or_country_centroid_addresses():
    async def go():
        engine, db = await _db()
        merchant = _user()
        db.add(merchant)
        await db.commit()
        with pytest.raises(HTTPException) as e:
            await shipments.create_shipment(db, merchant, _delivery(
                delivery_location=LocationModel(address="somewhere unknown", city="")))
        assert e.value.status_code == 422
        with pytest.raises(HTTPException) as e:
            await shipments.create_shipment(db, merchant, _delivery(
                delivery_location=LocationModel(address="x", city="y", lat=9.0820, lng=8.6753)))
        assert e.value.status_code == 422 and "too vague" in e.value.detail
        await db.close(); await engine.dispose()
    run(go())


def test_vehicle_type_aliases_and_validation():
    assert shipments.normalize_vehicle_type("Keke") == "tricycle"
    assert shipments.normalize_vehicle_type("okada") == "motorcycle"
    assert compatible_types("bike") == ["bike", "motorcycle"]
    with pytest.raises(HTTPException):
        shipments.normalize_vehicle_type("spaceship")


def test_storage_and_carrier_pricing_are_phase2(monkeypatch):
    async def go():
        engine, db = await _db()
        merchant = _user()
        db.add(merchant)
        await db.commit()
        with pytest.raises(HTTPException) as e:
            await shipments.create_shipment(db, merchant, OrderCreate(order_type="storage", slots_needed=4))
        assert e.value.status_code == 403 and e.value.detail["code"] == "feature_disabled"
        with pytest.raises(HTTPException) as e:
            await shipments.create_shipment(db, merchant, _delivery(logistics_partner_id="p1"))
        assert e.value.detail["feature"] == "providers"
        await db.close(); await engine.dispose()
    monkeypatch.setattr("config.STORAGE_ENABLED", False)
    monkeypatch.setattr("config.PROVIDERS_ENABLED", False)
    run(go())


# ── matching respects vehicle requirements ──

def test_keke_job_only_offered_to_keke_and_size_floor_respected():
    async def go():
        engine, db = await _db()
        merchant = _user()
        keke_driver, bike_driver, van_driver = _driver(), _driver(), _driver()
        db.add_all([merchant, keke_driver, bike_driver, van_driver])
        await db.flush()
        db.add_all([
            Asset(owner_id=keke_driver.id, name="Keke", asset_type="tricycle", status="available", size_class="micro"),
            Asset(owner_id=bike_driver.id, name="Bike", asset_type="motorcycle", status="available", size_class="micro"),
            Asset(owner_id=van_driver.id, name="Van", asset_type="van", status="available", size_class="large"),
        ])
        await db.commit()

        keke = await matching.find_eligible_drivers(*LAGOS, vehicle_types=compatible_types("tricycle"),
                                                    city_keys={"lagos"}, db=db)
        assert [d["driver_id"] for d in keke] == [keke_driver.id]

        big = await matching.find_eligible_drivers(*LAGOS, min_vehicle_size="medium", city_keys={"lagos"}, db=db)
        assert [d["driver_id"] for d in big] == [van_driver.id]

        okada = await matching.find_eligible_drivers(*LAGOS, vehicle_types=compatible_types("bike"),
                                                     city_keys={"lagos"}, db=db)
        assert [d["driver_id"] for d in okada] == [bike_driver.id]
        await db.close(); await engine.dispose()
    run(go())


def test_state_fallback_no_longer_crashes():
    async def go():
        engine, db = await _db()
        d = _driver(business_state="Lagos")
        db.add(d)
        await db.flush()
        db.add(Asset(owner_id=d.id, name="Bike", asset_type="bike", status="available"))
        await db.commit()
        found = await matching.find_eligible_drivers(*LAGOS, state="Lagos", city_keys=None, db=db)
        assert len(found) == 1
        await db.close(); await engine.dispose()
    run(go())


def test_dispatch_offers_only_matching_vehicle():
    async def go():
        engine, db = await _db()
        # Wallet rule: independent drivers need >= max(₦100, 2% commission) to be offered jobs
        merchant, keke_driver, bike_driver = _user(), _driver(wallet_balance=500), _driver(wallet_balance=500)
        db.add_all([merchant, keke_driver, bike_driver])
        await db.flush()
        db.add_all([
            Asset(owner_id=keke_driver.id, name="Keke", asset_type="tricycle", status="available"),
            Asset(owner_id=bike_driver.id, name="Bike", asset_type="bike", status="available"),
        ])
        await db.commit()
        order, result = await shipments.create_shipment(db, merchant, _delivery(vehicle_type="keke"), dispatch=True)
        assert order.vehicle_type == "tricycle" and order.auto_dispatch is True
        assert [d["driver_id"] for d in result["new"]] == [keke_driver.id]
        await db.close(); await engine.dispose()
    run(go())


# ── stores ──

def test_store_upsert_by_external_id_and_default():
    async def go():
        engine, db = await _db()
        m = _user()
        db.add(m)
        await db.commit()
        s1, created = await stores.upsert_store_by_external(db, m.id, "V-1", {"name": "Vendor One", "address": "Marina", "city": "Lagos"})
        assert created and s1.is_default and (s1.pickup_lat, s1.pickup_lng) == LAGOS
        s1b, created = await stores.upsert_store_by_external(db, m.id, "V-1", {"name": "Vendor 1 Ltd"})
        assert not created and s1b.id == s1.id and s1b.name == "Vendor 1 Ltd"
        s2 = await stores.create_store(db, m.id, {"name": "Branch", "city": "Ikeja", "is_default": True})
        await db.refresh(s1)
        assert s2.is_default and not s1.is_default
        with pytest.raises(HTTPException):
            await stores.create_store(db, m.id, {"name": "Dup", "external_id": "V-1"})
        await db.close(); await engine.dispose()
    run(go())


# ── bulk dispatch ──

def test_bulk_dry_run_then_create_rows_independently():
    async def go():
        engine, db = await _db()
        m = _user()
        db.add(m)
        await db.commit()
        await stores.create_store(db, m.id, {"name": "HQ", "address": "Marina", "city": "Lagos"})
        rows = [
            commerce.BulkOrderRow(delivery_address="Allen Ave Ikeja", delivery_city="Ikeja",
                                  recipient_phone="0803", items="2 x Shoes, Bag", offered_price=3000,
                                  external_order_id="A-1"),
            commerce.BulkOrderRow(delivery_address="nowhere", delivery_city="", recipient_phone="0803"),
            commerce.BulkOrderRow(delivery_city="Lekki"),  # no recipient contact
        ]
        preview = await commerce.bulk_orders(commerce.BulkOrderRequest(rows=rows, dry_run=True), m, db)
        assert (preview["ok"], preview["failed"]) == (1, 2)
        assert preview["rows"][0]["delivery_fee"] == 3000
        assert (await db.execute(select(Order))).scalars().all() == []

        created = await commerce.bulk_orders(commerce.BulkOrderRequest(rows=rows[:1], dry_run=False, dispatch=False), m, db)
        order = await db.get(Order, created["rows"][0]["order_id"])
        assert order.source == "bulk" and order.external_order_id == "A-1" and order.store_id
        assert [(i["name"], i["quantity"]) for i in order.items] == [("Shoes", 2), ("Bag", 1)]
        await db.close(); await engine.dispose()
    run(go())


# ── /v1 shipments ──

def _auth(user_id):
    return V1AuthContext(user_id=user_id, api_key_id="key-1", scopes=["all"])


def test_v1_single_vendor_shipment_dispatches_to_drivers():
    async def go():
        engine, db = await _db()
        m, d = _user(), _driver(wallet_balance=500)  # wallet rule: >= max(₦100, 2% commission)
        db.add_all([m, d])
        await db.flush()
        db.add(Asset(owner_id=d.id, name="Bike", asset_type="bike", status="available"))
        await db.commit()
        req = CreateShipmentRequest(
            pickup={"address": "12 Marina", "city": "Lagos"},
            delivery={"address": "Allen Ave Ikeja", "city": "Ikeja", "contact_name": "Ada", "contact_phone": "0803"},
            items=[{"name": "Phone"}], offered_price=2000, external_order_id="SHOP-9", metadata={"cart": 7},
        )
        res = await v1_shipments.create_shipment(req, _auth(m.id), db, None)
        data = res["data"]
        assert data["dispatch"]["offered_to"] == 1 and data["status"] == "dispatched"
        assert data["external_order_id"] == "SHOP-9" and data["metadata"] == {"cart": 7}
        assert data["recipient"]["name"] == "Ada"
        await db.close(); await engine.dispose()
    run(go())


def test_v1_marketplace_batch_one_shipment_per_vendor():
    async def go():
        engine, db = await _db()
        m = _user()
        db.add(m)
        await db.commit()
        await stores.upsert_store_by_external(db, m.id, "VEND-A", {"name": "A", "address": "Marina", "city": "Lagos"})
        await stores.upsert_store_by_external(db, m.id, "VEND-B", {"name": "B", "address": "Lekki", "city": "Lagos"})
        req = CreateShipmentBatchRequest(
            external_order_id="JUM-100", dispatch=False,
            delivery={"address": "Allen Ave Ikeja", "city": "Ikeja"},
            recipient={"name": "Tolu", "phone": "0809"},
            shipments=[{"store_external_id": "VEND-A", "items": [{"name": "Shoe"}]},
                       {"store_external_id": "VEND-B", "items": [{"name": "Bag"}], "offered_price": 1800}],
        )
        res = await v1_shipments.create_shipment_batch(req, _auth(m.id), db, None)
        parts = res["data"]["shipments"]
        assert res["data"]["count"] == 2
        assert {p["pickup"]["lat"] for p in parts} == {LAGOS[0], 6.4698}
        assert {p["external_order_id"] for p in parts} == {"JUM-100"}

        bad = CreateShipmentBatchRequest(delivery={"city": "Ikeja"}, shipments=[{"store_external_id": "NOPE"}])
        with pytest.raises(HTTPException) as e:
            await v1_shipments.create_shipment_batch(bad, _auth(m.id), db, None)
        assert e.value.status_code == 404 and e.value.detail["error"]["code"] == "NOT_FOUND"
        assert len((await db.execute(select(Order))).scalars().all()) == 2   # nothing half-created
        await db.close(); await engine.dispose()
    run(go())


def test_v1_requires_pickup_or_store():
    with pytest.raises(ValueError):
        CreateShipmentRequest(delivery={"city": "Ikeja"})


# ── driver location ──

def test_one_location_fix_trails_every_active_order():
    async def go():
        engine, db = await _db()
        m, d = _user(), _driver(current_lat=None, current_lng=None, last_location_at=None)
        db.add_all([m, d])
        await db.flush()
        now = datetime.now(timezone.utc)
        o1 = Order(merchant_id=m.id, order_type="delivery", tracking_code="T1", status="in_transit",
                   assigned_driver_id=d.id, job_accepted_at=now, delivery_lat=IKEJA[0], delivery_lng=IKEJA[1])
        o2 = Order(merchant_id=m.id, order_type="delivery", tracking_code="T2", status="matched",
                   assigned_driver_id=d.id, job_accepted_at=now)
        done = Order(merchant_id=m.id, order_type="delivery", tracking_code="T3", status="delivered",
                     assigned_driver_id=d.id, job_accepted_at=now)
        db.add_all([o1, o2, done])
        await db.commit()
        res = await record_driver_location(db, d, *LAGOS)
        assert {o["tracking_code"] for o in res["active_orders"]} == {"T1", "T2"}
        assert d.current_lat == LAGOS[0] and d.last_location_at is not None
        assert len((await db.execute(select(OrderLocation))).scalars().all()) == 2
        t1 = next(o for o in res["active_orders"] if o["tracking_code"] == "T1")
        assert t1["eta_minutes"] and t1["eta_minutes"] > 0
        await db.close(); await engine.dispose()
    run(go())


def test_payout_is_fee_minus_commission():
    p = payout_for(10000)
    assert p["commission"] == 200 and p["driver_payout"] == 9800


# ── provider gating ──

def test_provider_registration_blocked_in_phase1(monkeypatch):
    import routers.auth as auth
    monkeypatch.setattr("config.PROVIDERS_ENABLED", False)

    async def go():
        engine, db = await _db()
        with pytest.raises(HTTPException) as e:
            await auth.register(UserRegister(email="Co@X.com", password="secret123", full_name="Co",
                                             phone="0800", intended_role="provider", business_name="Co"), db)
        assert e.value.status_code == 403
        await db.close(); await engine.dispose()
    run(go())


# ── password reset ──

def test_password_reset_is_single_use_and_not_a_login_token(monkeypatch):
    import routers.auth as auth
    from dependencies import hash_password, verify_password, get_current_user

    async def no_email(*a, **kw):
        return False
    import notifications
    monkeypatch.setattr(notifications, "send_email", no_email)

    async def go():
        engine, db = await _db()
        u = _user(email="ada@shop.ng", password_hash=hash_password("oldpass1"))
        db.add(u)
        await db.commit()

        unknown = await auth.forgot_password(auth.ForgotPasswordRequest(email="nobody@x.ng"), db)
        res = await auth.forgot_password(auth.ForgotPasswordRequest(email="ADA@shop.ng"), db)
        assert unknown["message"] == res["message"]           # no account enumeration
        token = res["dev_reset_link"].split("token=", 1)[1]

        # A reset token is never accepted as a session
        with pytest.raises(HTTPException) as e:
            await get_current_user(authorization=f"Bearer {token}", db=db)
        assert e.value.status_code == 401

        await auth.reset_password(auth.ResetPasswordRequest(token=token, password="newpass1"), db)
        await db.refresh(u)
        assert verify_password("newpass1", u.password_hash)

        with pytest.raises(HTTPException) as e:                 # single use
            await auth.reset_password(auth.ResetPasswordRequest(token=token, password="another1"), db)
        assert e.value.status_code == 400
        await db.close(); await engine.dispose()
    run(go())


# ── regression: delivery status must survive the commission lock ──

def test_delivery_status_persists_with_autoflush_off():
    """The app's sessions use autoflush=False. Commission's locked reload
    (populate_existing) used to discard the unsaved status='delivered', leaving
    the order 'in_transit' while still charging commission."""
    from services.delivery_completion import complete_delivery

    async def go():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
        db = Session()
        m, d = _user(), _driver(wallet_balance=1000)
        db.add_all([m, d])
        await db.flush()
        o = Order(merchant_id=m.id, order_type="delivery", tracking_code="T-REG", status="in_transit",
                  assigned_driver_id=d.id, job_accepted_at=datetime.now(timezone.utc), delivery_fee=5000)
        db.add(o)
        await db.commit()

        order, changed = await complete_delivery(db, o.id, actor_id=d.id, method="test")
        assert changed
        fresh = Session()
        row = await fresh.get(Order, o.id)
        assert row.status == "delivered"
        assert row.commission_deducted and float(row.commission_amount) == 100.0
        await fresh.close(); await db.close(); await engine.dispose()
    run(go())
