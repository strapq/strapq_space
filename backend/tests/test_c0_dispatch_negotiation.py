"""
C0 tests: company-scoped dispatch, negotiation on top of offers, multi-order
drivers and the auto-dispatch flag. In-memory SQLite, no network.

Run:  python -m pytest tests/test_c0_dispatch_negotiation.py -q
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
from models import User, Asset, Order, OrderOffer, LogisticsPartner, PriceNegotiation  # noqa: E402
from schemas import NegotiationOfferRequest  # noqa: E402
import dependencies  # noqa: E402
import services.commission as commission  # noqa: E402
import services.delivery_codes as delivery_codes  # noqa: E402
import services.matching as matching  # noqa: E402
import services.dispatch_cycle as cycle  # noqa: E402
from services import negotiation as rules  # noqa: E402
from services.job_claim import claim_order, driver_capacity  # noqa: E402
import routers.negotiation as neg_router  # noqa: E402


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
             phone="0800", roles=["merchant"], active_role="merchant", wallet_balance=0)
    d.update(kw)
    return User(**d)


def _driver(**kw) -> User:
    d = dict(roles=["driver"], active_role="driver", verification_status="verified",
             driver_onboarding_complete=True, driver_status="online",
             current_lat=6.5244, current_lng=3.3792, current_city_key="lagos",
             last_location_at=datetime.now(timezone.utc), driver_type="independent")
    d.update(kw)
    return _user(**d)


def _bike(owner_id) -> Asset:
    return Asset(owner_id=owner_id, name="Bike", asset_type="bike", status="available")


def _order(merchant_id, **kw) -> Order:
    oid = str(uuid.uuid4())
    d = dict(id=oid, tracking_code=f"STQ-{oid[:8]}", merchant_id=merchant_id, order_type="delivery",
             status="dispatched", pickup_lat=6.52, pickup_lng=3.37, pickup_city="Lagos",
             delivery_fee=2000.0, total_price=2000.0, created_at=datetime.now(timezone.utc))
    d.update(kw)
    return Order(**d)


@pytest.fixture
def quiet(monkeypatch):
    """Stub side effects: wallet check, delivery codes, notifications, refills."""
    async def allowed(*a, **kw):
        return {"allowed": True}

    async def no_codes(*a, **kw):
        return []

    async def noop(*a, **kw):
        return None

    refills = []

    async def fake_fill(order, db, *a, **kw):
        refills.append(order.id)
        return {"new": [], "active_count": 0, "city": "Lagos"}

    monkeypatch.setattr(commission, "check_wallet_for_job", allowed)
    monkeypatch.setattr(delivery_codes, "issue_codes_for_order", no_codes)
    monkeypatch.setattr(delivery_codes, "send_code_emails", noop)
    monkeypatch.setattr(dependencies, "notify_user", noop)
    monkeypatch.setattr(neg_router, "notify_user", noop)
    monkeypatch.setattr(matching, "fill_offers", fake_fill)
    monkeypatch.setattr(neg_router, "fill_offers", fake_fill)
    return refills


# ── company-scoped matching ──

def test_company_order_only_matches_company_drivers():
    async def go():
        engine, db = await _db()
        owner = _user(roles=["provider"], active_role="provider")
        own_driver = _driver(driver_type="managed", company_id=owner.id)
        other_company = _user(roles=["provider"], active_role="provider")
        rival_driver = _driver(driver_type="managed", company_id=other_company.id)
        freelancer = _driver()
        db.add_all([owner, other_company, own_driver, rival_driver, freelancer])
        await db.flush()
        db.add_all([_bike(d.id) for d in (own_driver, rival_driver, freelancer)])
        await db.commit()

        everyone = await matching.find_eligible_drivers(6.5244, 3.3792, city_keys={"lagos"}, db=db)
        assert {d["driver_id"] for d in everyone} == {own_driver.id, rival_driver.id, freelancer.id}

        scoped = await matching.find_eligible_drivers(6.5244, 3.3792, city_keys={"lagos"}, db=db,
                                                      company_user_id=owner.id)
        assert [d["driver_id"] for d in scoped] == [own_driver.id]
        await db.close(); await engine.dispose()
    run(go())


# ── negotiation policy ──

def test_negotiation_policy_per_mode():
    async def go():
        engine, db = await _db()
        merchant = _user()
        owner = _user(roles=["provider"], active_role="provider")
        partner = LogisticsPartner(user_id=owner.id, business_name="FastTrack",
                                   allow_driver_negotiation=True, negotiation_max_markup_pct=25)
        own_driver = _driver(driver_type="managed", company_id=owner.id)
        freelancer = _driver()
        db.add_all([merchant, owner, own_driver, freelancer, partner])
        await db.flush()
        company_order = _order(merchant.id, assigned_partner_id=partner.id, delivery_fee=2000.0)
        open_order = _order(merchant.id)
        db.add_all([company_order, open_order])
        await db.commit()

        p = await rules.driver_policy(db, company_order, own_driver)
        assert p["allowed"] and p["max_price"] == 2500.0

        p = await rules.driver_policy(db, company_order, freelancer)
        assert not p["allowed"]

        p = await rules.driver_policy(db, open_order, freelancer)
        assert p["allowed"] and p["max_price"] is None

        partner.allow_driver_negotiation = False
        await db.commit()
        p = await rules.driver_policy(db, company_order, own_driver)
        assert not p["allowed"] and "fixed rates" in p["reason"]
        # Managed driver on an open-marketplace order follows the company setting too
        p = await rules.driver_policy(db, open_order, own_driver)
        assert not p["allowed"]
        await db.close(); await engine.dispose()
    run(go())


# ── negotiation endpoints ──

def test_driver_counter_then_merchant_accepts_assigns_at_agreed_price(quiet):
    async def go():
        engine, db = await _db()
        merchant, driver, other = _user(), _driver(), _driver()
        db.add_all([merchant, driver, other])
        await db.flush()
        order = _order(merchant.id)
        db.add(order)
        await db.flush()
        db.add_all([OrderOffer(order_id=order.id, driver_id=driver.id, status="offered"),
                    OrderOffer(order_id=order.id, driver_id=other.id, status="offered")])
        await db.commit()

        res = await neg_router.start_or_counter_negotiation(order.id, NegotiationOfferRequest(price=2600), driver, db)
        neg_id = res["negotiation_id"]
        assert res["status"] == "driver_countered"

        # The driver can't accept their own price
        with pytest.raises(HTTPException) as e:
            await neg_router.accept_negotiation(order.id, neg_id, driver, db)
        assert e.value.status_code == 400

        res = await neg_router.accept_negotiation(order.id, neg_id, merchant, db)
        assert res["agreed_price"] == 2600.0

        await db.refresh(order)
        assert order.assigned_driver_id == driver.id and order.job_accepted_at is not None
        assert float(order.delivery_fee) == 2600.0
        offers = {o.driver_id: o.status for o in (await db.execute(select(OrderOffer))).scalars()}
        assert offers == {driver.id: "accepted", other.id: "superseded"}
        neg = await db.get(PriceNegotiation, neg_id)
        assert neg.status == "accepted" and float(neg.agreed_price) == 2600.0
        await db.close(); await engine.dispose()
    run(go())


def test_only_offered_drivers_can_negotiate_and_company_cap_applies(quiet):
    async def go():
        engine, db = await _db()
        merchant = _user()
        owner = _user(roles=["provider"], active_role="provider")
        partner = LogisticsPartner(user_id=owner.id, business_name="Metro", negotiation_max_markup_pct=10)
        driver = _driver(driver_type="managed", company_id=owner.id)
        stranger = _driver()
        db.add_all([merchant, owner, driver, stranger, partner])
        await db.flush()
        order = _order(merchant.id, assigned_partner_id=partner.id, delivery_fee=2000.0)
        db.add(order)
        await db.flush()
        db.add(OrderOffer(order_id=order.id, driver_id=driver.id, status="offered"))
        await db.commit()

        with pytest.raises(HTTPException) as e:
            await neg_router.start_or_counter_negotiation(order.id, NegotiationOfferRequest(price=2100), stranger, db)
        assert e.value.status_code == 403

        with pytest.raises(HTTPException) as e:
            await neg_router.start_or_counter_negotiation(order.id, NegotiationOfferRequest(price=2300), driver, db)
        assert e.value.status_code == 400 and "2,200" in e.value.detail

        res = await neg_router.start_or_counter_negotiation(order.id, NegotiationOfferRequest(price=2200), driver, db)
        assert res["status"] == "driver_countered"
        await db.close(); await engine.dispose()
    run(go())


def test_merchant_decline_frees_the_slot(quiet):
    async def go():
        engine, db = await _db()
        merchant, driver = _user(), _driver()
        db.add_all([merchant, driver])
        await db.flush()
        order = _order(merchant.id)
        db.add(order)
        await db.flush()
        offer = OrderOffer(order_id=order.id, driver_id=driver.id, status="offered")
        db.add(offer)
        await db.commit()

        res = await neg_router.start_or_counter_negotiation(order.id, NegotiationOfferRequest(price=3000), driver, db)
        out = await neg_router.decline_negotiation(order.id, res["negotiation_id"], merchant, db)
        assert out["status"] == "declined"
        await db.refresh(offer)
        assert (offer.status, offer.reason) == ("removed", "price_declined")
        assert quiet == [order.id]  # next-best driver search triggered
        await db.close(); await engine.dispose()
    run(go())


# ── multi-order drivers ──

def test_driver_stays_online_until_capacity(quiet):
    async def go():
        engine, db = await _db()
        merchant = _user()
        driver = _driver(max_active_orders=2)
        db.add_all([merchant, driver])
        await db.flush()
        o1, o2, o3 = (_order(merchant.id) for _ in range(3))
        db.add_all([o1, o2, o3])
        await db.flush()
        db.add_all([OrderOffer(order_id=o.id, driver_id=driver.id, status="offered") for o in (o1, o2, o3)])
        await db.commit()

        await claim_order(db, order_id=o1.id, driver=driver)
        await db.refresh(driver)
        assert driver.driver_status == "online"
        live = (await db.execute(select(OrderOffer).where(OrderOffer.status == "offered"))).scalars().all()
        assert {o.order_id for o in live} == {o2.id, o3.id}  # still receiving offers

        await claim_order(db, order_id=o2.id, driver=driver)
        await db.refresh(driver)
        assert driver.driver_status == "busy"
        o3_offer = (await db.execute(select(OrderOffer).where(OrderOffer.order_id == o3.id))).scalar_one()
        assert (o3_offer.status, o3_offer.reason) == ("expired", "driver_busy")
        await db.close(); await engine.dispose()
    run(go())


def test_single_order_driver_cannot_take_a_second(quiet):
    async def go():
        engine, db = await _db()
        merchant, driver = _user(), _driver()  # default limit 1
        db.add_all([merchant, driver])
        await db.flush()
        o1, o2 = _order(merchant.id), _order(merchant.id)
        db.add_all([o1, o2])
        await db.flush()
        db.add_all([OrderOffer(order_id=o.id, driver_id=driver.id, status="offered") for o in (o1, o2)])
        await db.commit()

        await claim_order(db, order_id=o1.id, driver=driver)
        # The second offer was withdrawn when the driver hit their limit
        with pytest.raises(HTTPException) as e:
            await claim_order(db, order_id=o2.id, driver=driver)
        assert e.value.status_code == 409
        await db.close(); await engine.dispose()
    run(go())


def test_company_caps_driver_capacity():
    async def go():
        engine, db = await _db()
        owner = _user(roles=["provider"], active_role="provider")
        partner = LogisticsPartner(user_id=owner.id, business_name="Co", max_orders_per_driver=2)
        driver = _driver(driver_type="managed", company_id=owner.id, max_active_orders=5)
        freelancer = _driver(max_active_orders=9)
        db.add_all([owner, partner, driver, freelancer])
        await db.commit()
        assert await driver_capacity(db, driver) == 2
        assert await driver_capacity(db, freelancer) == 5  # hard ceiling
        await db.close(); await engine.dispose()
    run(go())


# ── dispatch cycle interplay ──

def test_offer_under_negotiation_is_not_timed_out():
    async def go():
        engine, db = await _db()
        now = datetime.now(timezone.utc)
        merchant, d1, d2 = _user(), _driver(), _driver()
        db.add_all([merchant, d1, d2])
        await db.flush()
        order = _order(merchant.id)
        db.add(order)
        await db.flush()
        old = now - timedelta(hours=1)
        negotiating = OrderOffer(order_id=order.id, driver_id=d1.id, status="offered", offered_at=old)
        silent = OrderOffer(order_id=order.id, driver_id=d2.id, status="offered", offered_at=old)
        db.add_all([negotiating, silent,
                    PriceNegotiation(order_id=order.id, driver_id=d1.id, merchant_price=2000, latest_price=2500,
                                     latest_by="driver", status="driver_countered", round_count=1,
                                     expires_at=now + timedelta(minutes=5))])
        await db.commit()

        res = await cycle.expire_stale_offers(db, 300, now=now)
        assert res["expired"] == 1
        await db.refresh(negotiating); await db.refresh(silent)
        assert negotiating.status == "offered" and silent.status == "expired"
        await db.close(); await engine.dispose()
    run(go())


def test_redispatch_skips_orders_without_auto_dispatch():
    async def go():
        engine, db = await _db()
        merchant = _user()
        db.add(merchant)
        await db.flush()
        auto = _order(merchant.id, status="pending", auto_dispatch=True)
        manual = _order(merchant.id, status="pending", auto_dispatch=False)
        db.add_all([auto, manual])
        await db.commit()
        found = await cycle.open_delivery_orders(db, max_age_hours=24, limit=10)
        assert [o.id for o in found] == [auto.id]
        await db.close(); await engine.dispose()
    run(go())
