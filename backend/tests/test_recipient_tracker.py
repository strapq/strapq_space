"""
Recipient tracker (/r/{token}) for recipients not on strapQ, and recipient modes
(self / on_platform / off_platform / email_only) on the live order view.

Run:  python -m pytest tests/test_recipient_tracker.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timezone

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from models import User, Order  # noqa: E402
import dependencies  # noqa: E402
from dependencies import create_access_token  # noqa: E402
from services import recipient_tracker as rt  # noqa: E402
import routers.recipient_tracker as tracker_router  # noqa: E402
import routers.order_live as order_live  # noqa: E402


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def noop(*a, **kw):
        return None
    monkeypatch.setattr(dependencies, "notify_user", noop)


def _user(**kw):
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="Ada Obi", phone="08031110000",
             roles=["merchant"], active_role="merchant", business_name="Shoe Hub")
    d.update(kw)
    return User(**d)


def _order(merchant, driver=None, **kw):
    d = dict(id=str(uuid.uuid4()), tracking_code=f"SQ-{uuid.uuid4().hex[:6]}", merchant_id=merchant.id,
             order_type="delivery", status="matched" if driver else "dispatched",
             off_platform_recipient_name="Tolu", off_platform_recipient_phone="+234 809 111 2222",
             delivery_address="5 Allen Ave", delivery_city="Ikeja", delivery_lat=6.6, delivery_lng=3.35)
    if driver:
        d.update(assigned_driver_id=driver.id, job_accepted_at=datetime.now(timezone.utc))
    d.update(kw)
    return Order(**d)


def test_recipient_modes():
    m = _user()
    assert rt.recipient_mode(_order(m)) == "off_platform"
    assert rt.recipient_mode(_order(m, recipient_is_sender=True)) == "self"
    assert rt.recipient_mode(_order(m, recipient_user_id="someone-else")) == "on_platform"
    assert rt.recipient_mode(_order(m, off_platform_recipient_phone=None, recipient_email="a@b.ng")) == "email_only"
    assert rt.recipient_mode(_order(m, off_platform_recipient_phone=None)) == "self"
    o = _order(m)
    url = rt.ensure_tracker(o)
    assert url.endswith(o.recipient_track_token) and "/r/" in url
    assert rt.ensure_tracker(o) == url                     # stable until rotated
    assert rt.ensure_tracker(_order(m, recipient_is_sender=True)) is None


class Env:
    async def __aenter__(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)()
        app = FastAPI()
        app.include_router(tracker_router.router)
        app.include_router(order_live.router)

        async def _get_db():
            yield self.db
        app.dependency_overrides[get_db] = _get_db
        self.c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        self.merchant = _user()
        self.driver = _user(roles=["driver"], active_role="driver", full_name="Tunde Bakare", phone="08022223333",
                            vehicle_type="tricycle", vehicle_plate="LAG-1KK", business_name=None)
        self.db.add_all([self.merchant, self.driver])
        await self.db.commit()
        return self

    async def __aexit__(self, *exc):
        await self.c.aclose()
        await self.db.close()
        await self.engine.dispose()

    def h(self, user):
        return {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}


def test_off_platform_tracker_unlock_live_and_close():
    async def go():
        async with Env() as env:
            o = _order(env.merchant, env.driver)
            rt.ensure_tracker(o)
            env.db.add(o)
            await env.db.commit()
            tok = o.recipient_track_token

            # sender sees the link on the live view; recipient mode drives the panel
            live = (await env.c.get(f"/api/orders/{o.id}/live", headers=env.h(env.merchant))).json()
            assert live["recipient_mode"] == "off_platform" and live["recipient_tracker"]["url"].endswith(tok)
            assert live["can_view_code"] is True

            st = (await env.c.get(f"/api/r/{tok}")).json()
            assert st["state"] == "locked" and st["sender_name"] == "Shoe Hub" and "delivery" not in st
            assert (await env.c.get(f"/api/r/{tok}/live")).status_code == 401
            assert (await env.c.get("/api/r/not-a-token")).status_code == 404

            r = await env.c.post(f"/api/r/{tok}/unlock", json={"last4": "1111"})
            assert r.status_code == 403 and r.json()["detail"]["attempts_left"] == 4
            r = await env.c.post(f"/api/r/{tok}/unlock", json={"last4": "2222"})
            assert r.status_code == 200
            access = r.json()["access_token"]
            # the access token can't be used to log in as anyone
            from fastapi import HTTPException
            with pytest.raises(HTTPException):
                await dependencies.get_current_user(authorization=f"Bearer {access}", db=env.db)

            lv = (await env.c.get(f"/api/r/{tok}/live", headers={"X-Recipient-Access": access})).json()
            assert lv["state"] == "open" and lv["driver"]["name"] == "Tunde" and lv["driver"]["phone"] == "08022223333"
            assert lv["delivery_code"] and len(lv["delivery_code"]) == 6

            # rotating the link cuts off the old link and its access token
            r = await env.c.post(f"/api/orders/{o.id}/recipient-tracker", headers=env.h(env.merchant), json={"rotate": True})
            new_tok = r.json()["url"].rsplit("/", 1)[1]
            assert new_tok != tok
            assert (await env.c.get(f"/api/r/{tok}")).status_code == 404
            assert (await env.c.get(f"/api/r/{new_tok}/live", headers={"X-Recipient-Access": access})).status_code == 401

            # delivered → closed, no code
            o.status, o.delivery_verified_at = "delivered", datetime.now(timezone.utc)
            await env.db.commit()
            closed = (await env.c.get(f"/api/r/{new_tok}")).json()
            assert closed["state"] == "closed" and "delivery_code" not in closed
            assert (await env.c.post(f"/api/r/{new_tok}/unlock", json={"last4": "2222"})).json()["state"] == "closed"
    run(go())


def test_wrong_digits_lock_the_tracker():
    async def go():
        async with Env() as env:
            o = _order(env.merchant, env.driver)
            rt.ensure_tracker(o)
            env.db.add(o)
            await env.db.commit()
            tok = o.recipient_track_token
            for _ in range(rt.UNLOCK_MAX_ATTEMPTS):
                await env.c.post(f"/api/r/{tok}/unlock", json={"last4": "0000"})
            r = await env.c.post(f"/api/r/{tok}/unlock", json={"last4": "2222"})   # right digits, but locked
            assert r.status_code == 429 and r.json()["detail"]["code"] == "locked"
            assert (await env.c.get(f"/api/r/{tok}")).json()["locked_for_seconds"] > 0
    run(go())


def test_self_and_on_platform_modes_have_no_tracker_link():
    async def go():
        async with Env() as env:
            me = _order(env.merchant, env.driver, recipient_is_sender=True,
                        off_platform_recipient_phone=env.merchant.phone)
            other = _user(roles=["basic"], active_role="basic", phone="08099990000")
            env.db.add_all([me, other])
            await env.db.commit()
            on = _order(env.merchant, env.driver, recipient_user_id=other.id)
            env.db.add(on)
            await env.db.commit()

            live = (await env.c.get(f"/api/orders/{me.id}/live", headers=env.h(env.merchant))).json()
            assert live["recipient_mode"] == "self" and live["recipient_tracker"] is None and live["can_view_code"]
            r = await env.c.post(f"/api/orders/{me.id}/recipient-tracker", headers=env.h(env.merchant))
            assert r.status_code == 409 and r.json()["detail"]["code"] == "recipient_self"

            live = (await env.c.get(f"/api/orders/{on.id}/live", headers=env.h(other))).json()
            assert live["my_role"] == "recipient" and live["recipient_mode"] == "on_platform" and live["can_view_code"]
            slive = (await env.c.get(f"/api/orders/{on.id}/live", headers=env.h(env.merchant))).json()
            assert slive["can_view_code"] is False          # the on-platform recipient holds the code
            r = await env.c.post(f"/api/orders/{on.id}/recipient-tracker", headers=env.h(env.merchant))
            assert r.status_code == 409 and r.json()["detail"]["code"] == "recipient_on_platform"
    run(go())
