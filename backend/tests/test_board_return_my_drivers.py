"""
Later deliveries (board), 2 counter-offers per side, max 5 board offers, My Drivers (save + notify +
targeted requests), 500 m first-pass search, return trips (any vehicle).

Run: python -m pytest tests/test_board_return_my_drivers.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timezone, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from models import User, Asset, Order, OrderOffer, Notification  # noqa: E402
from dependencies import create_access_token  # noqa: E402
import services.matching as matching  # noqa: E402
import routers.orders as orders_router  # noqa: E402
import routers.board as board_router  # noqa: E402
import routers.return_trips as return_trips_router  # noqa: E402
import routers.my_drivers as my_drivers_router  # noqa: E402
import routers.negotiation as negotiation_router  # noqa: E402
import routers.drivers as drivers_router  # noqa: E402
import routers.chat as chat_router  # noqa: E402

PICKUP = {"address": "14 Allen Avenue (Landmark: First Bank)", "city": "Ikeja", "state": "Lagos",
          "lat": 6.6018, "lng": 3.3515}
DROP = {"address": "22 Ring Road", "landmark": "Mokola roundabout", "city": "Ibadan", "state": "Oyo",
        "lat": 7.3775, "lng": 3.9470}
SOON = (datetime.now(timezone.utc) + timedelta(days=3)).date().isoformat()
LATER = (datetime.now(timezone.utc) + timedelta(days=5)).date().isoformat()


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def fake_city(lat, lng, typed=None):
        return ({typed.lower()} if typed else set()), typed
    monkeypatch.setattr(matching, "match_city_keys", fake_city)


class Env:
    async def __aenter__(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)()
        app = FastAPI()
        for r in (orders_router, board_router, return_trips_router, my_drivers_router,
                  negotiation_router, drivers_router, chat_router):
            app.include_router(r.router)

        async def _db():
            yield self.db
        app.dependency_overrides[get_db] = _db
        self.c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        return self

    async def __aexit__(self, *a):
        await self.c.aclose()
        await self.db.close()
        await self.engine.dispose()

    @staticmethod
    def h(u):
        return {"Authorization": f"Bearer {create_access_token({'sub': u.id})}"}

    async def sender(self, name="Amaka Eze"):
        u = User(id=str(uuid.uuid4()), email=f"{uuid.uuid4().hex[:8]}@s.t", password_hash="x", full_name=name,
                 phone="08011112222", roles=["merchant"], active_role="merchant", verification_status="verified")
        self.db.add(u)
        await self.db.commit()
        return u

    async def driver(self, name="Emeka Obi", vehicle="van", wheels=4, city="Ikeja", lat=6.6018, lng=3.3515):
        uid = str(uuid.uuid4())
        u = User(id=uid, email=f"{uid[:8]}@d.t", password_hash="x", full_name=name, phone="0809" + uid[:7],
                 roles=["driver"], active_role="driver", verification_status="verified",
                 driver_onboarding_complete=True, driver_status="online", current_city=city,
                 current_city_key=city.lower(), current_lat=lat, current_lng=lng,
                 last_location_at=datetime.now(timezone.utc), driver_type="independent", wallet_balance=50000,
                 vehicle_type=vehicle, vehicle_wheels=wheels)
        self.db.add(u)
        await self.db.flush()
        self.db.add(Asset(owner_id=uid, name=vehicle, asset_type=vehicle, wheeler_type=wheels, status="available"))
        await self.db.commit()
        return u

    def order_body(self, **kw):
        body = {"order_type": "delivery", "pickup_location": PICKUP, "delivery_location": DROP,
                "items": [{"name": "Shoes", "quantity": 2, "unit": "carton",
                           "image_url": "https://cdn.strapq.com/p/shoes.jpg"}],
                "recipient_is_sender": True, "offered_price": 4000}
        body.update(kw)
        return body


def test_later_delivery_board_offers_counters_and_safe_details():
    async def go():
        async with Env() as env:
            s = await env.sender()
            d1 = await env.driver("Ikeja Van", vehicle="van", city="Ikeja")
            far = await env.driver("Abuja Van", vehicle="van", city="Abuja", lat=9.07, lng=7.49)
            bike = await env.driver("Ikeja Bike", vehicle="motorcycle", wheels=2, city="Ikeja")
            more = [await env.driver(f"Van {i}", city="Ikeja") for i in range(5)]

            r = await env.c.post("/api/orders", headers=env.h(s), json=env.order_body(
                is_instant=False, preferred_date=SOON, date_window_end=LATER, vehicle_types=["van"]))
            assert r.status_code == 200, r.text
            oid = r.json()["id"]
            assert r.json()["dispatched_to"] == 0                 # Later: nobody is auto-offered
            order = await env.db.get(Order, oid)
            assert order.is_instant is False and order.auto_dispatch is False

            # Recommended = same city + matching vehicle; others still see it under "all"
            b1 = (await env.c.get("/api/driver/board", headers=env.h(d1))).json()
            assert [c["id"] for c in b1["recommended"]] == [oid]
            card = b1["recommended"][0]
            assert "Allen" not in str(card) and "08011112222" not in str(card) and "Ring Road" not in str(card)
            assert card["pickup_area"] == "Ikeja, Lagos" and card["items"][0]["image_url"]
            assert card["pickup_landmark"] == "First Bank" and card["delivery_landmark"] == "Mokola roundabout"
            assert card["items"][0]["quantity"] == 2 and card["items"][0]["unit"] == "carton" and "weight_kg" not in card["items"][0]
            assert card["closes_at"].startswith(LATER) and card["recommended_reason"] == "You're in the pickup city"
            ibadan = await env.driver("Ibadan Van", city="Ibadan", lat=7.38, lng=3.94)
            rec = (await env.c.get("/api/driver/board", headers=env.h(ibadan))).json()["recommended"]
            assert rec[0]["recommended_reason"] == "You're in the destination city"
            bfar = (await env.c.get("/api/driver/board", headers=env.h(far))).json()
            assert bfar["recommended"] == [] and [c["id"] for c in bfar["all"]] == [oid]
            bbike = (await env.c.get("/api/driver/board", headers=env.h(bike))).json()
            assert bbike["all"][0]["vehicle_match"] is False
            assert (await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(bike),
                                     json={"price": 3000})).status_code == 403

            # Offers: max 5 drivers
            r = await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(d1), json={"price": 4800})
            assert r.status_code == 200, r.text
            neg_id = r.json()["negotiation_id"]
            assert (await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(d1),
                                     json={"price": 4700})).status_code == 409   # use counter instead
            for d in more[:4]:
                assert (await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(d),
                                         json={"price": 5000})).status_code == 200
            assert (await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(more[4]),
                                     json={"price": 4500})).status_code == 409
            assert oid not in [c["id"] for c in (await env.c.get("/api/driver/board", headers=env.h(more[4]))).json()["all"]]

            # Sender sees the offers (target 5, Later)
            offers = (await env.c.get(f"/api/orders/{oid}/offers", headers=env.h(s))).json()
            assert offers["is_instant"] is False and offers["target"] == 5 and offers["active_count"] == 5
            assert offers["closes_at"].startswith(LATER)
            first = next(a for a in offers["active"] if a["driver"]["id"] == d1.id)
            assert first["driver"]["full_name"] == "Ikeja Van" and "rating" in first["driver"] and first["offer_price"] == 4800.0
            listing = next(o for o in (await env.c.get("/api/orders", headers=env.h(s))).json() if o["id"] == oid)
            assert listing["offers_count"] == 5 and listing["is_instant"] is False

            # 2 counter-offers each, then locked
            for i, (mp, dp) in enumerate([(4200, 4600), (4300, 4400)], start=1):
                r = await env.c.post(f"/api/orders/{oid}/negotiate", headers=env.h(s),
                                     json={"price": mp, "negotiation_id": neg_id})
                assert r.status_code == 200 and r.json()["negotiation"]["merchant_counters"] == i
                r = await env.c.post(f"/api/orders/{oid}/negotiate", headers=env.h(d1), json={"price": dp})
                assert r.status_code == 200 and r.json()["negotiation"]["driver_counters"] == i
            r = await env.c.post(f"/api/orders/{oid}/negotiate", headers=env.h(s),
                                 json={"price": 4350, "negotiation_id": neg_id})
            assert r.status_code == 400

            r = await env.c.post(f"/api/orders/{oid}/negotiate/{neg_id}/accept", headers=env.h(s))
            assert r.status_code == 200 and r.json()["agreed_price"] == 4400.0
            await env.db.refresh(order)
            assert order.assigned_driver_id == d1.id
            assert (await env.c.get("/api/driver/board", headers=env.h(more[0]))).json()["all"] == []
            # Chat opens as soon as the driver has the job
            r = await env.c.post(f"/api/orders/{oid}/chat", headers=env.h(d1), json={"message": "On my way on the 15th"})
            assert r.status_code == 200, r.text
            msgs = (await env.c.get(f"/api/orders/{oid}/chat", headers=env.h(s))).json()["messages"]
            assert msgs[0]["message"] == "On my way on the 15th"
            assert (await env.c.post(f"/api/orders/{oid}/chat", headers=env.h(more[0]),
                                     json={"message": "hi"})).status_code == 403
    run(go())


def test_board_offers_survive_driver_going_offline_and_dispatch_timeout():
    async def go():
        async with Env() as env:
            from services.dispatch_cycle import expire_stale_offers
            s = await env.sender()
            d = await env.driver()
            oid = (await env.c.post("/api/orders", headers=env.h(s), json=env.order_body(
                is_instant=False, preferred_date=SOON))).json()["id"]
            assert (await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(d), json={})).status_code == 200
            await matching.expire_driver_offers(d.id, env.db)
            res = await expire_stale_offers(env.db, 0, now=datetime.now(timezone.utc) + timedelta(hours=1))
            assert res["expired"] == 0
            offer = (await env.db.execute(select(OrderOffer).where(OrderOffer.order_id == oid))).scalar_one()
            assert offer.status == "offered"
    run(go())


def test_instant_500m_first_pass_then_wider():
    async def go():
        async with Env() as env:
            s = await env.sender()
            await env.driver("Two km away", lat=PICKUP["lat"] + 0.018, lng=PICKUP["lng"])
            m = (await env.c.post("/api/orders/match", headers=env.h(s),
                                  json=env.order_body(max_radius_km=0.5))).json()
            assert m["matches"] == [] and m["radius_capped"] is True and m["max_radius_km"] == 0.5
            m = (await env.c.post("/api/orders/match", headers=env.h(s), json=env.order_body())).json()
            assert [x["full_name"] for x in m["matches"]] == ["Two km away"] and m["max_radius_km"] == 50.0
    run(go())


def test_my_drivers_save_notify_and_targeted_requests():
    async def go():
        async with Env() as env:
            s = await env.sender("Amaka Eze")
            fav = await env.driver("Emeka Obi", lat=PICKUP["lat"] + 0.2, lng=PICKUP["lng"])   # ~22 km away
            near = await env.driver("Bola Near")                                              # at the pickup

            assert (await env.c.post("/api/my-drivers", headers=env.h(s), json={
                "driver_id": fav.id, "preferred_name": "Emeka (van)"})).status_code == 403   # no delivery yet
            env.db.add(Order(id=str(uuid.uuid4()), merchant_id=s.id, order_type="delivery", status="delivered",
                             tracking_code="SQ-DONE", assigned_driver_id=fav.id, delivery_fee=2000))
            await env.db.commit()
            r = await env.c.post("/api/my-drivers", headers=env.h(s), json={
                "driver_id": fav.id, "preferred_name": "Emeka (van)"})
            assert r.status_code == 200 and r.json()["created"] is True
            notes = (await env.db.execute(select(Notification).where(Notification.user_id == fav.id))).scalars().all()
            assert any("Congratulations, Amaka is now your customer. You can now get multiple delivery offers"
                       in (n.body or "") for n in notes)
            assert [d["preferred_name"] for d in (await env.c.get("/api/my-drivers", headers=env.h(s))).json()["drivers"]] == ["Emeka (van)"]

            # My Drivers only: the nearby stranger is not offered, the far favourite is
            body = env.order_body(delivery_audience="my_drivers", target_driver_ids=[fav.id])
            m = (await env.c.post("/api/orders/match", headers=env.h(s), json=body)).json()
            assert [x["driver_id"] for x in m["matches"]] == [fav.id] and m["matches"][0]["is_saved_driver"]
            r = await env.c.post("/api/orders/auto-dispatch", headers=env.h(s), json=body)
            assert [d["driver_id"] for d in r.json()["drivers"]] == [fav.id]
            jobs = (await env.c.get("/api/driver/pending-jobs", headers=env.h(fav))).json()["pending_jobs"]
            # Instant job: full addresses before accepting; items show quantity + unit, not weight
            assert jobs[0]["from_saved_customer"] is True and jobs[0]["delivery_location"]["address"] == DROP["address"]
            assert jobs[0]["pickup_location"]["address"] == PICKUP["address"]
            notes = (await env.db.execute(select(Notification).where(Notification.user_id == fav.id))).scalars().all()
            assert any("Amaka sent you a delivery request" in (n.body or "") for n in notes)

            # Both: favourite + nearby drivers
            r = await env.c.post("/api/orders/auto-dispatch", headers=env.h(s), json=env.order_body(
                delivery_audience="both", target_driver_ids=[fav.id]))
            assert {d["driver_id"] for d in r.json()["drivers"]} == {fav.id, near.id}

            # Later + My Drivers: direct offer to the favourite, hidden from other drivers' board
            r = await env.c.post("/api/orders", headers=env.h(s), json=env.order_body(
                is_instant=False, preferred_date=SOON, delivery_audience="my_drivers", target_driver_ids=[fav.id]))
            assert r.json()["dispatched_to"] == 1
            assert (await env.c.get("/api/driver/board", headers=env.h(near))).json()["all"] == []
            # Later job in the offers tab: area + landmark only
            later = next(j for j in (await env.c.get("/api/driver/pending-jobs", headers=env.h(fav))).json()["pending_jobs"]
                         if j["id"] == r.json()["id"])
            assert later["pickup_location"]["address"] is None and later["pickup_location"]["landmark"] == "First Bank"
            assert later["delivery_location"]["lat"] is None

            # my_drivers without a selection is rejected
            assert (await env.c.post("/api/orders", headers=env.h(s), json=env.order_body(
                delivery_audience="my_drivers"))).status_code == 422
    run(go())


def test_return_trips_any_vehicle_and_booking():
    async def go():
        async with Env() as env:
            s = await env.sender()
            bike = await env.driver("Okada", vehicle="motorcycle", wheels=2)
            keke = await env.driver("Keke", vehicle="tricycle", wheels=3)
            truck = await env.driver("Musa Truck", vehicle="truck", wheels=6)
            trip = {"origin_city": "Lagos", "origin_state": "Lagos", "destination_city": "Kano",
                    "destination_state": "Kano", "cargo_types": ["non_perishable", "flammable"],
                    "depart_date": SOON, "depart_time": "06:00", "price": 60000}
            for d in (bike, keke):              # any number of wheels can post
                assert (await env.c.get("/api/driver/return-trips", headers=env.h(d))).json()["eligible"] is True
                r = await env.c.post("/api/driver/return-trips", headers=env.h(d), json={**trip, "price": None})
                assert r.status_code == 200 and r.json()["vehicle_wheels"] == d.vehicle_wheels, r.text
                await env.c.post(f"/api/driver/return-trips/{r.json()['id']}/close", headers=env.h(d))
            r = await env.c.post("/api/driver/return-trips", headers=env.h(truck), json=trip)
            assert r.status_code == 200, r.text
            tid = r.json()["id"]

            found = (await env.c.get("/api/return-trips?origin_state=Lagos&cargo_type=flammable", headers=env.h(s))).json()
            assert [t["id"] for t in found["trips"]] == [tid] and found["trips"][0]["driver"]["name"] == "Musa"
            assert (await env.c.get("/api/return-trips?cargo_type=perishable", headers=env.h(s))).json()["trips"] == []

            r = await env.c.post(f"/api/return-trips/{tid}/book", headers=env.h(s), json=env.order_body(
                offered_price=None, items=[{"name": "Paint drums", "quantity": 4, "unit": "drum", "weight_kg": 80,
                                            "image_url": "https://cdn.strapq.com/p/paint.jpg"}]))
            assert r.status_code == 200, r.text
            order = await env.db.get(Order, r.json()["id"])
            assert order.return_trip_id == tid and float(order.delivery_fee) == 60000.0 and order.is_instant is False
            offer = (await env.db.execute(select(OrderOffer).where(OrderOffer.order_id == order.id))).scalar_one()
            assert offer.driver_id == truck.id and offer.status == "offered"
            assert (await env.c.get("/api/driver/board", headers=env.h(bike))).json()["all"] == []   # not on the board
    run(go())


def test_rate_limits_on_driver_search_and_board_offers():
    async def go():
        async with Env() as env:
            s = await env.sender()
            body = env.order_body()
            codes = [(await env.c.post("/api/orders/match", headers=env.h(s), json=body)).status_code for _ in range(21)]
            assert codes[:20] == [200] * 20 and codes[20] == 429
            r = await env.c.post("/api/orders/match", headers=env.h(s), json=body)
            assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
            # Another user has their own window
            other = await env.sender("Other Person")
            assert (await env.c.post("/api/orders/match", headers=env.h(other), json=body)).status_code == 200
    run(go())


def test_rate_limit_window_slides():
    from services import rate_limit
    from fastapi import HTTPException
    rate_limit.reset()
    for i in range(3):
        rate_limit.check("t", "k", 3, 60, now=100.0 + i)
    with pytest.raises(HTTPException) as e:
        rate_limit.check("t", "k", 3, 60, now=110.0)
    assert e.value.status_code == 429
    rate_limit.check("t", "k", 3, 60, now=160.5)        # oldest hit left the window
