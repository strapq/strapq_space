"""Upfront payment: drivers can ask for a % of the fee before pickup when they accept an instant
offer, offer on a Delivery Request, counter, or post a return trip. The sender agrees by accepting;
the driver confirms receipt."""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from models import Order  # noqa: E402
import routers.order_live as order_live_router  # noqa: E402
from tests.test_board_return_my_drivers import Env, SOON, run, offline  # noqa: E402,F401


class UpEnv(Env):
    async def __aenter__(self):
        await super().__aenter__()
        # the live-order router isn't in the base app: mount it on the same ASGI app
        self.c._transport.app.include_router(order_live_router.router)  # type: ignore[attr-defined]
        return self


def test_board_offer_with_upfront_then_sender_accepts_and_driver_confirms():
    async def go():
        async with UpEnv() as env:
            s = await env.sender()
            d = await env.driver()
            oid = (await env.c.post("/api/orders", headers=env.h(s), json=env.order_body(
                is_instant=False, preferred_date=SOON))).json()["id"]

            assert (await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(d),
                                     json={"price": 5000, "upfront_percent": 120})).status_code == 422
            r = await env.c.post(f"/api/driver/board/{oid}/offer", headers=env.h(d),
                                 json={"price": 5000, "upfront_percent": 30})
            assert r.status_code == 200, r.text
            neg = r.json()["negotiation"]
            assert neg["upfront_percent"] == 30 and neg["upfront_amount"] == 1500.0

            offers = (await env.c.get(f"/api/orders/{oid}/offers", headers=env.h(s))).json()
            assert offers["active"][0]["negotiation"]["upfront_percent"] == 30

            # driver counters at a new price; omitting upfront keeps 30 %
            await env.c.post(f"/api/orders/{oid}/negotiate", headers=env.h(s),
                             json={"price": 4000, "negotiation_id": neg["id"]})
            r = await env.c.post(f"/api/orders/{oid}/negotiate", headers=env.h(d), json={"price": 4600})
            assert r.json()["negotiation"]["upfront_percent"] == 30

            r = await env.c.post(f"/api/orders/{oid}/negotiate/{neg['id']}/accept", headers=env.h(s))
            assert r.status_code == 200, r.text
            order = await env.db.get(Order, oid)
            await env.db.refresh(order)
            assert order.upfront_percent == 30 and float(order.upfront_amount) == 1380.0

            live = (await env.c.get(f"/api/orders/{oid}/live", headers=env.h(s))).json()["payment"]
            assert live["upfront_required"] and live["upfront_amount"] == 1380.0 and not live["upfront_paid"]
            assert live["can_confirm_upfront"] is False                      # sender can't confirm
            assert (await env.c.post(f"/api/orders/{oid}/upfront-received", headers=env.h(s))).status_code == 403
            r = await env.c.post(f"/api/orders/{oid}/upfront-received", headers=env.h(d))
            assert r.status_code == 200 and r.json()["upfront_paid"] is True
            dl = (await env.c.get(f"/api/orders/{oid}/live", headers=env.h(d))).json()["payment"]
            assert dl["upfront_paid"] and dl["can_confirm_upfront"] is False
    run(go())


def test_instant_accept_with_upfront_waits_for_sender_plain_accept_unchanged():
    async def go():
        async with UpEnv() as env:
            s = await env.sender()
            d = await env.driver()
            oid = (await env.c.post("/api/orders/auto-dispatch", headers=env.h(s),
                                    json=env.order_body())).json()["id"]
            r = await env.c.post(f"/api/driver/jobs/{oid}/accept", headers=env.h(d), json={"upfront_percent": 50})
            assert r.status_code == 200 and r.json()["status"] == "awaiting_sender", r.text
            order = await env.db.get(Order, oid)
            await env.db.refresh(order)
            assert order.assigned_driver_id is None                          # not imposed unilaterally
            neg = r.json()["negotiation"]
            assert neg["upfront_percent"] == 50 and neg["latest_price"] == 4000.0
            r = await env.c.post(f"/api/orders/{oid}/negotiate/{neg['id']}/accept", headers=env.h(s))
            assert r.status_code == 200, r.text
            await env.db.refresh(order)
            assert order.assigned_driver_id == d.id and order.upfront_percent == 50 and float(order.upfront_amount) == 2000.0

            # plain accept (no body / 0 %) still claims straight away, with no upfront
            d2 = await env.driver("Second Van")
            oid2 = (await env.c.post("/api/orders/auto-dispatch", headers=env.h(s),
                                     json=env.order_body())).json()["id"]
            r = await env.c.post(f"/api/driver/jobs/{oid2}/accept", headers=env.h(d2), json={"upfront_percent": 0})
            assert r.status_code == 200 and r.json()["status"] == "accepted", r.text
            o2 = await env.db.get(Order, oid2)
            await env.db.refresh(o2)
            assert o2.assigned_driver_id == d2.id and o2.upfront_percent is None
    run(go())


def test_return_trip_upfront_carries_into_booking():
    async def go():
        async with UpEnv() as env:
            s = await env.sender()
            d = await env.driver("Musa Truck", vehicle="truck", wheels=6)
            r = await env.c.post("/api/driver/return-trips", headers=env.h(d), json={
                "origin_state": "Lagos", "destination_state": "Kano", "cargo_types": ["general"],
                "depart_date": SOON, "price": 60000, "upfront_percent": 20})
            assert r.status_code == 200 and r.json()["upfront_percent"] == 20, r.text
            tid = r.json()["id"]
            listed = (await env.c.get("/api/return-trips", headers=env.h(s))).json()["trips"]
            assert listed[0]["upfront_percent"] == 20
            b = await env.c.post(f"/api/return-trips/{tid}/book", headers=env.h(s), json=env.order_body(offered_price=None))
            assert b.status_code == 200 and b.json()["upfront_percent"] == 20 and b.json()["upfront_amount"] == 12000.0, b.text
            jobs = (await env.c.get("/api/driver/pending-jobs", headers=env.h(d))).json()["pending_jobs"]
            assert jobs[0]["upfront_percent"] == 20
            # accepting keeps the trip's condition (already agreed by booking)
            r = await env.c.post(f"/api/driver/jobs/{b.json()['id']}/accept", headers=env.h(d), json={"upfront_percent": 20})
            assert r.json()["status"] == "accepted", r.text
            order = await env.db.get(Order, b.json()["id"])
            await env.db.refresh(order)
            assert order.upfront_percent == 20 and float(order.upfront_amount) == 12000.0
    run(go())
