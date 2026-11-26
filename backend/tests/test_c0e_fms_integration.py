"""C0e — Fleet-system (FMS) integration: dispatch modes, driver sync, assign, handover, webhooks.

Run: pytest tests/test_c0e_fms_integration.py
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

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from database import Base  # noqa: E402
from models import User, Order, OrderOffer, Asset, LogisticsPartner, Notification  # noqa: E402
import services.matching as matching  # noqa: E402
import services.v1.webhook_dispatcher as wd  # noqa: E402
from services import fms  # noqa: E402
from services.delivery_codes import issue_codes_for_order  # noqa: E402
from services.v1.auth import V1AuthContext  # noqa: E402
import routers.v1.dispatch as dispatch  # noqa: E402
import routers.v1.fleet as v1fleet  # noqa: E402


def run(coro):
    return asyncio.run(coro)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="U " + uid[:4],
             phone=f"0701{uuid.uuid4().int % 10**7:07d}", roles=["merchant"], active_role="merchant",
             wallet_balance=0)
    d.update(kw)
    return User(**d)


def _app_driver(company, **kw) -> User:
    return _user(roles=["driver"], active_role="driver", driver_type="managed", company_id=company.id,
                 driver_status="online", verification_status="verified", driver_onboarding_complete=True,
                 current_lat=6.60, current_lng=3.35, last_location_at=datetime.now(timezone.utc),
                 current_city_key="ikeja", max_active_orders=3, **kw)


async def _setup(db, mode):
    company = _user(roles=["provider"], active_role="provider", offers_transportation=True,
                    business_name="FastFleet", wallet_balance=10000)
    merchant = _user(business_name="Shop", wallet_balance=50000)
    db.add_all([company, merchant])
    await db.commit()
    partner = LogisticsPartner(user_id=company.id, business_name="FastFleet", dispatch_mode=mode,
                               coverage_states=["Lagos"], max_orders_per_driver=3)
    app_drv = _app_driver(company, full_name="App Ada")
    fms_drv = _app_driver(company, full_name="FMS Femi", fms_only=True, external_id="F-1")
    db.add_all([partner, app_drv, fms_drv])
    await db.commit()
    db.add_all([Asset(owner_id=app_drv.id, name="Bike A", asset_type="bike", status="available"),
                Asset(owner_id=fms_drv.id, name="Bike F", asset_type="bike", status="available")])
    order = Order(id=str(uuid.uuid4()), merchant_id=merchant.id, order_type="delivery", status="pending",
                  tracking_code="SQ-" + uuid.uuid4().hex[:8], pickup_city="Ikeja", pickup_state="Lagos",
                  pickup_lat=6.60, pickup_lng=3.35, delivery_city="Lekki", delivery_address="1 Admiralty Way",
                  delivery_fee=3000, total_price=3000, assigned_partner_id=partner.id)
    db.add(order)
    await db.commit()
    return company, merchant, partner, app_drv, fms_drv, order


@pytest.fixture
def hooks(monkeypatch):
    sent = []

    async def fake_dispatch(db, *, user_id, event, data):
        sent.append((user_id, event, data))
        return 1

    async def city(lat, lng, name=None):
        return {"ikeja"}, "Ikeja"

    monkeypatch.setattr(wd, "dispatch_event", fake_dispatch)
    monkeypatch.setattr(matching, "match_city_keys", city)
    return sent


def test_own_system_skips_app_offers_and_sends_job_offered(hooks):
    async def go():
        engine, db = await _db()
        company, _, partner, app_drv, fms_drv, order = await _setup(db, "own_system")
        res = await matching.fill_offers(order, db, notify=False)
        assert res["new"] == [] and order.status == "dispatched" and order.job_offered_at
        assert [e for _, e, _ in hooks] == ["job.offered"] and hooks[0][0] == company.id
        assert hooks[0][2]["job_id"] == order.id and "code" not in hooks[0][2]
        # Re-running the dispatch cycle doesn't re-send
        await matching.fill_offers(order, db, notify=False)
        assert len(hooks) == 1
        # It's in the FMS's offered queue
        ctx = V1AuthContext(user_id=company.id, api_key_id="k")
        jobs = await dispatch.list_jobs(auth=ctx, db=db, status="offered", page=1, per_page=20)
        assert [j["job_id"] for j in jobs["data"]] == [order.id]
        await engine.dispose()
    run(go())


def test_hybrid_offers_app_drivers_but_never_fms_only(hooks):
    async def go():
        engine, db = await _db()
        _, _, _, app_drv, fms_drv, order = await _setup(db, "hybrid")
        res = await matching.fill_offers(order, db, notify=False)
        assert [d["driver_id"] for d in res["new"]] == [app_drv.id]     # fms_only excluded
        assert [e for _, e, _ in hooks] == ["job.offered"]
        # strapq_app mode sends no webhooks at all
        engine2, db2 = await _db()
        *_, order2 = await _setup(db2, "strapq_app")
        hooks.clear()
        await matching.fill_offers(order2, db2, notify=False)
        assert hooks == []
        await engine.dispose()
        await engine2.dispose()
    run(go())


def test_driver_sync_links_by_phone_and_lists_only_company_drivers(hooks):
    async def go():
        engine, db = await _db()
        company, merchant, _, app_drv, _, _ = await _setup(db, "own_system")
        app_drv.phone = "0803 555 1234"
        outsider = _user(roles=["driver"], active_role="driver")
        db.add(outsider)
        await db.commit()
        ctx = V1AuthContext(user_id=company.id, api_key_id="k")

        r = await v1fleet.upsert_driver("EXT-9", v1fleet.UpsertDriverRequest(phone="+2348035551234"), auth=ctx, db=db)
        assert r["data"]["action"] == "linked" and r["data"]["id"] == app_drv.id
        r = await v1fleet.upsert_driver("EXT-10", v1fleet.UpsertDriverRequest(name="Kemi", vehicle_type="tricycle"),
                                        auth=ctx, db=db)
        assert r["data"]["action"] == "created" and r["data"]["fms_only"]
        r = await v1fleet.upsert_driver("EXT-10", v1fleet.UpsertDriverRequest(vehicle_plate="LAG-1"), auth=ctx, db=db)
        assert r["data"]["action"] == "updated" and r["data"]["vehicle_plate"] == "LAG-1"
        with pytest.raises(HTTPException):
            await v1fleet.upsert_driver("EXT-11", v1fleet.UpsertDriverRequest(phone="0700"), auth=ctx, db=db)

        listed = await v1fleet.list_drivers(auth=ctx, db=db, status=None, page=1, per_page=50)
        ids = {d["id"] for d in listed["data"]}
        assert app_drv.id in ids and outsider.id not in ids and merchant.id not in ids

        loc = await v1fleet.update_driver_locations(v1fleet.LocationsRequest(locations=[
            v1fleet.DriverLocation(external_id="EXT-10", lat=6.5, lng=3.4, status="online"),
            v1fleet.DriverLocation(external_id="NOPE", lat=6.5, lng=3.4),
        ]), auth=ctx, db=db)
        assert loc["data"] == {"updated": 1, "unknown": ["NOPE"]}
        # Another company can't touch these drivers
        other = V1AuthContext(user_id=merchant.id, api_key_id="k2")
        loc = await v1fleet.update_driver_locations(v1fleet.LocationsRequest(locations=[
            v1fleet.DriverLocation(external_id="EXT-10", lat=1, lng=1)]), auth=other, db=db)
        assert loc["data"]["updated"] == 0
        await engine.dispose()
    run(go())


def test_fms_assign_pickup_and_deliver_with_code(hooks):
    async def go():
        engine, db = await _db()
        company, merchant, partner, app_drv, fms_drv, order = await _setup(db, "own_system")
        await matching.fill_offers(order, db, notify=False)
        ctx = V1AuthContext(user_id=company.id, api_key_id="k")

        # Someone else's key can't see or assign it
        with pytest.raises(HTTPException) as e:
            await dispatch.assign_job(order.id, dispatch.AssignRequest(external_driver_id="F-1"),
                                      auth=V1AuthContext(user_id=merchant.id, api_key_id="x"), db=db)
        assert e.value.status_code == 404

        out = await dispatch.assign_job(order.id, dispatch.AssignRequest(external_driver_id="F-1"), auth=ctx, db=db)
        assert out["data"]["driver"]["external_id"] == "F-1" and out["data"]["status"] in ("matched", "in_transit")
        assert "job.assigned" in [e for _, e, _ in hooks]
        # Repeat = same result; another driver = 409
        again = await dispatch.assign_job(order.id, dispatch.AssignRequest(external_driver_id="F-1"), auth=ctx, db=db)
        assert again["data"]["driver"]["id"] == fms_drv.id
        with pytest.raises(HTTPException) as e:
            await dispatch.assign_job(order.id, dispatch.AssignRequest(driver_id=app_drv.id), auth=ctx, db=db)
        assert e.value.status_code == 409

        r = await dispatch.update_job_status(order.id, dispatch.StatusRequest(status="picked_up", item_count=2),
                                             auth=ctx, db=db)
        assert r["data"]["awaiting_vendor_confirmation"]
        # Vendor confirms in strapQ → in transit; the recipient holds the code
        order.pickup_verified, order.status = True, "in_transit"
        await db.commit()
        issued = await issue_codes_for_order(db, order, reissue=True)
        await db.commit()
        code = issued[0][1]
        with pytest.raises(HTTPException):
            await dispatch.update_job_status(order.id, dispatch.StatusRequest(status="delivered",
                                             code="000000" if code != "000000" else "111111"), auth=ctx, db=db)
        done = await dispatch.update_job_status(order.id, dispatch.StatusRequest(status="delivered", code=code),
                                                auth=ctx, db=db)
        assert done["data"]["status"] == "delivered"
        assert "job.completed" in [e for _, e, _ in hooks]
        # The FMS payloads never carry the code
        assert not any(code in str(d) for _, _, d in hooks)
        await engine.dispose()
    run(go())


def test_reject_hands_job_back_to_merchant(hooks):
    async def go():
        engine, db = await _db()
        company, merchant, partner, *_, order = await _setup(db, "own_system")
        await matching.fill_offers(order, db, notify=False)
        ctx = V1AuthContext(user_id=company.id, api_key_id="k")
        await dispatch.reject_job(order.id, dispatch.RejectRequest(reason="No riders in Ikeja"), auth=ctx, db=db)
        await db.refresh(order)
        assert order.assigned_partner_id is None and order.status == "pending"
        notes = (await db.execute(select(Notification).where(Notification.user_id == merchant.id))).scalars().all()
        assert any("declined" in n.title.lower() for n in notes)
        with pytest.raises(HTTPException) as e:
            await dispatch.get_job(order.id, auth=ctx, db=db)
        assert e.value.status_code == 404
        await engine.dispose()
    run(go())
