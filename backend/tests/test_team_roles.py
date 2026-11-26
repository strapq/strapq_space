"""
Team members & custom roles (launch Phase 1 / 1G): permission catalogue + presets,
invite / accept, acting for a business via X-Act-As, and backend enforcement.
In-memory SQLite, no network (geocoding / city lookup / notifications stubbed).

Run:  python -m pytest tests/test_team_roles.py -q
"""
import asyncio
import pathlib
import sys
import uuid

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from models import User, Order, BusinessMember, BusinessRole  # noqa: E402
import dependencies  # noqa: E402
from dependencies import create_access_token, resolve_actor, require_permission, as_actor  # noqa: E402
from services import permissions as perms  # noqa: E402
import routers.geocoding as geocoding  # noqa: E402
import services.matching as matching  # noqa: E402
import services.shipment_service as shipments  # noqa: E402
import routers.team as team  # noqa: E402
import routers.orders as orders  # noqa: E402
import routers.wallet as wallet  # noqa: E402
import routers.api_keys as api_keys  # noqa: E402
import routers.commerce as commerce  # noqa: E402

LAGOS = (6.5244, 3.3792)
IKEJA = (6.6018, 3.3515)


def run(coro):
    return asyncio.run(coro)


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
    monkeypatch.setattr(team, "notify_user", noop)
    monkeypatch.setattr(orders, "notify_user", noop)

    import notifications
    sent = []

    async def fake_send_email(to_email, to_name, subject, html_body):
        sent.append(to_email)
        return False  # behave like "ZeptoMail not configured"
    monkeypatch.setattr(notifications, "send_email", fake_send_email)
    return sent


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="User " + uid[:4],
             phone="0800" + uid[:6], roles=["merchant"], active_role="merchant", wallet_balance=0)
    d.update(kw)
    return User(**d)


ORDER_JSON = {
    "order_type": "delivery",
    "items": [{"name": "Box", "quantity": 1}],
    "pickup_location": {"address": "12 Marina", "city": "Lagos", "state": "Lagos"},
    "delivery_location": {"address": "5 Allen Ave Ikeja", "city": "Ikeja", "state": "Lagos"},
    "offered_price": 2500,
    "recipient_phone": "08031234567",
    "auto_dispatch": False,
}


class Env:
    """Mini app (team + orders + wallet + api keys + commerce) on one in-memory session."""

    async def __aenter__(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)()
        app = FastAPI()
        for r in (team.router, commerce.router, orders.router, wallet.router, api_keys.router):
            app.include_router(r)

        async def _get_db():
            yield self.db
        app.dependency_overrides[get_db] = _get_db
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.owner = _user(business_name="Ada Stores", email="owner@t.local")
        self.agent = _user(email="Agent@T.local", full_name="Agent A")
        self.stranger = _user()
        self.db.add_all([self.owner, self.agent, self.stranger])
        await self.db.commit()
        return self

    async def __aexit__(self, *exc):
        await self.client.aclose()
        await self.db.close()
        await self.engine.dispose()

    def h(self, user, act_as=None):
        headers = {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}
        if act_as:
            headers["X-Act-As"] = act_as.id if isinstance(act_as, User) else act_as
        return headers

    async def call(self, method, url, user=None, act_as=None, **kw):
        headers = self.h(user, act_as) if user else {}
        return await self.client.request(method, url, headers=headers, **kw)

    async def role_id(self, name):
        res = await self.call("GET", "/api/team/roles", self.owner)
        assert res.status_code == 200, res.text
        return next(r["id"] for r in res.json()["roles"] if r["name"] == name)

    async def join(self, user, role_name, label=None):
        """Owner invites `user` with a preset role; user accepts. Returns membership id."""
        res = await self.call("POST", "/api/team/members", self.owner,
                              json={"email": user.email, "role_id": await self.role_id(role_name), "label": label})
        assert res.status_code == 200, res.text
        token = res.json()["invite_path"].rsplit("/", 1)[-1]
        acc = await self.call("POST", f"/api/team/invites/{token}/accept", user)
        assert acc.status_code == 200, acc.text
        return acc.json()["membership_id"]


# ── catalogue / presets ──

def test_presets_and_has_permission():
    assert perms.has_permission(["*"], "wallet:withdraw")
    assert perms.has_permission(["orders:*"], "orders:cancel")
    assert not perms.has_permission(["orders:view"], "orders:create")
    assert not perms.has_permission(None, "orders:view")

    manager = set(perms.PRESETS["Manager"]["permissions"])
    assert "wallet:withdraw" not in manager and "team:manage" not in manager
    assert {"orders:create", "wallet:view", "api_keys:manage"} <= manager
    assert not any(perms.PERMISSIONS[p]["phase"] == 2 for p in manager)
    assert set(perms.PRESETS["Agent"]["permissions"]) == {"orders:view", "orders:create", "drivers:view"}
    assert set(perms.PRESETS["Dispatcher"]["permissions"]) == {
        "orders:view", "orders:create", "orders:dispatch", "orders:cancel", "drivers:view"}
    assert set(perms.PRESETS["Finance"]["permissions"]) == {"wallet:view", "reports:view", "orders:view"}
    assert perms.PRESETS["Owner"]["permissions"] == ["*"]

    assert perms.validate_permissions(["orders:view", "orders:view", "wallet:view"]) == ["orders:view", "wallet:view"]
    for bad in (["*"], ["nope:x"], ["fleet:manage"]):
        with pytest.raises(ValueError):
            perms.validate_permissions(bad)

    cat = perms.catalogue()
    assert {g["name"] for g in cat["groups"]} >= {"Orders", "Wallet", "Team", "Fleet"}
    assert any(p["key"] == "carriers:manage" and p["phase"] == 2 for p in cat["permissions"])


def test_roles_seeded_lazily_and_crud():
    async def go():
        async with Env() as env:
            res = await env.call("GET", "/api/team/roles", env.owner)
            names = {r["name"] for r in res.json()["roles"]}
            assert names == {"Manager", "Agent", "Dispatcher", "Finance"}
            assert all(r["is_system"] for r in res.json()["roles"])
            # second GET doesn't duplicate
            res = await env.call("GET", "/api/team/roles", env.owner)
            assert len(res.json()["roles"]) == 4

            bad = await env.call("POST", "/api/team/roles", env.owner, json={"name": "X", "permissions": ["nope"]})
            assert bad.status_code == 422
            star = await env.call("POST", "/api/team/roles", env.owner, json={"name": "X", "permissions": ["*"]})
            assert star.status_code == 422
            dup = await env.call("POST", "/api/team/roles", env.owner, json={"name": "agent", "permissions": ["orders:view"]})
            assert dup.status_code == 409

            res = await env.call("POST", "/api/team/roles", env.owner,
                                 json={"name": "Rider desk", "permissions": ["orders:view", "drivers:view"]})
            assert res.status_code == 200
            rid = res.json()["id"]
            res = await env.call("PATCH", f"/api/team/roles/{rid}", env.owner,
                                 json={"permissions": ["orders:view", "orders:create"]})
            assert res.json()["permissions"] == ["orders:view", "orders:create"]

            # role in use can't be deleted
            await env.call("POST", "/api/team/members", env.owner,
                           json={"email": "new.hire@t.local", "role_id": rid})
            res = await env.call("DELETE", f"/api/team/roles/{rid}", env.owner)
            assert res.status_code == 409

            # Another owner can't see / touch these roles
            res = await env.call("PATCH", f"/api/team/roles/{rid}", env.stranger, json={"name": "Hijack"})
            assert res.status_code == 404
    run(go())


# ── invite + accept ──

def test_invite_accept_and_memberships():
    async def go():
        async with Env() as env:
            agent_role = await env.role_id("Agent")
            me = await env.call("POST", "/api/team/members", env.owner,
                                json={"email": "OWNER@t.local", "role_id": agent_role})
            assert me.status_code == 400  # can't invite yourself

            res = await env.call("POST", "/api/team/members", env.owner,
                                 json={"email": "agent@t.local", "role_id": agent_role, "label": "Front desk"})
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["status"] == "pending" and body["existing_account"] is True
            assert body["invite_path"].startswith("/team/invite/") and body["invite_link"]
            token = body["invite_path"].rsplit("/", 1)[-1]

            again = await env.call("POST", "/api/team/members", env.owner,
                                   json={"email": "agent@t.local", "role_id": agent_role})
            assert again.status_code == 409

            prev = await env.call("GET", f"/api/team/invites/{token}")  # public
            assert prev.status_code == 200
            assert prev.json()["business_name"] == "Ada Stores"
            assert prev.json()["role"]["name"] == "Agent" and prev.json()["status"] == "pending"

            # Wrong account can't take someone else's invite
            wrong = await env.call("POST", f"/api/team/invites/{token}/accept", env.stranger)
            assert wrong.status_code == 403

            acc = await env.call("POST", f"/api/team/invites/{token}/accept", env.agent)
            assert acc.status_code == 200 and acc.json()["owner_id"] == env.owner.id

            mems = await env.call("GET", "/api/me/memberships", env.agent)
            assert mems.json() == [{
                "owner_id": env.owner.id, "business_name": "Ada Stores", "owner_name": env.owner.full_name,
                "business_logo_url": None, "role": "Agent", "role_id": agent_role,
                "permissions": ["orders:view", "orders:create", "drivers:view"],
                "membership_id": acc.json()["membership_id"], "label": "Front desk",
            }]
            assert (await env.call("GET", "/api/me/memberships", env.stranger)).json() == []

            members = (await env.call("GET", "/api/team/members", env.owner)).json()["members"]
            assert members[0]["status"] == "active" and members[0]["name"] == "Agent A"
            assert members[0]["invite_link"] is None

            resend = await env.call("POST", f"/api/team/members/{members[0]['id']}/resend", env.owner)
            assert resend.status_code == 409  # only pending invites
    run(go())


def test_invite_for_email_without_account(offline):
    async def go():
        async with Env() as env:
            res = await env.call("POST", "/api/team/members", env.owner,
                                 json={"email": "later@t.local", "role_id": await env.role_id("Finance")})
            assert res.status_code == 200 and res.json()["existing_account"] is False
            assert res.json()["email_sent"] is False  # email not delivered — request still succeeds
            assert offline == ["later@t.local"]
            token = res.json()["invite_path"].rsplit("/", 1)[-1]
            rs = await env.call("POST", f"/api/team/members/{res.json()['id']}/resend", env.owner)
            assert rs.status_code == 200 and rs.json()["invite_path"].endswith(token)

            newcomer = _user(email="Later@t.local")
            env.db.add(newcomer)
            await env.db.commit()
            acc = await env.call("POST", f"/api/team/invites/{token}/accept", newcomer)
            assert acc.status_code == 200
            assert acc.json()["permissions"] == ["wallet:view", "reports:view", "orders:view"]
            again = await env.call("POST", f"/api/team/invites/{token}/accept", env.stranger)
            assert again.status_code == 409
    run(go())


# ── enforcement ──

def test_agent_creates_orders_for_owner_but_no_wallet_or_team():
    async def go():
        async with Env() as env:
            await env.join(env.agent, "Agent")

            res = await env.call("POST", "/api/orders", env.agent, act_as=env.owner, json=ORDER_JSON)
            assert res.status_code == 200, res.text
            order = (await env.db.execute(select(Order).where(Order.id == res.json()["id"]))).scalar_one()
            assert order.merchant_id == env.owner.id
            assert order.meta["created_by"] == env.agent.id

            listed = await env.call("GET", "/api/orders", env.agent, act_as=env.owner)
            assert [o["id"] for o in listed.json()] == [order.id]
            own = await env.call("GET", "/api/orders", env.agent)  # no header → own account
            assert own.json() == []

            for method, url in (("GET", "/api/wallet"), ("GET", "/api/team/roles"),
                                ("GET", "/api/api-keys"), ("GET", "/api/stores"),
                                ("GET", f"/api/orders/{order.id}/offers")):
                denied = await env.call(method, url, env.agent, act_as=env.owner)
                assert denied.status_code == 403, url
            assert denied.json()["detail"]["code"] == "permission_denied"

            # Agent lacks orders:cancel
            cancel = await env.call("PUT", f"/api/orders/{order.id}/status", env.agent, act_as=env.owner,
                                    params={"new_status": "cancelled"})
            assert cancel.status_code == 403

            # The owner keeps full access without any header
            assert (await env.call("GET", "/api/wallet", env.owner)).status_code == 200
            assert (await env.call("GET", "/api/api-keys", env.owner)).status_code == 200
            assert (await env.call("GET", f"/api/orders/{order.id}/offers", env.owner)).status_code == 200
    run(go())


def test_dispatcher_can_cancel_for_owner():
    async def go():
        async with Env() as env:
            await env.join(env.agent, "Dispatcher")
            res = await env.call("POST", "/api/orders", env.owner, json=ORDER_JSON)
            oid = res.json()["id"]
            offers = await env.call("GET", f"/api/orders/{oid}/offers", env.agent, act_as=env.owner)
            assert offers.status_code == 200
            cancel = await env.call("PUT", f"/api/orders/{oid}/status", env.agent, act_as=env.owner,
                                    params={"new_status": "cancelled"})
            assert cancel.status_code == 200, cancel.text
            order = (await env.db.execute(select(Order).where(Order.id == oid))).scalar_one()
            await env.db.refresh(order)
            assert order.status == "cancelled"
            # A stranger still cannot touch the order (with or without a forged header)
            res2 = await env.call("POST", "/api/orders", env.owner, json=ORDER_JSON)
            for hdr in (None, env.owner):
                r = await env.call("PUT", f"/api/orders/{res2.json()['id']}/status", env.stranger, act_as=hdr,
                                   params={"new_status": "cancelled"})
                assert r.status_code == 403
    run(go())


def test_revoked_member_and_foreign_business_get_403():
    async def go():
        async with Env() as env:
            mid = await env.join(env.agent, "Agent")
            assert (await env.call("GET", "/api/orders", env.agent, act_as=env.owner)).status_code == 200

            # X-Act-As for a business you don't belong to
            r = await env.call("GET", "/api/orders", env.stranger, act_as=env.owner)
            assert r.status_code == 403
            r = await env.call("POST", "/api/orders", env.agent, act_as=env.stranger, json=ORDER_JSON)
            assert r.status_code == 403

            rv = await env.call("DELETE", f"/api/team/members/{mid}", env.owner)
            assert rv.json()["status"] == "revoked"
            r = await env.call("GET", "/api/orders", env.agent, act_as=env.owner)
            assert r.status_code == 403
            assert (await env.call("GET", "/api/me/memberships", env.agent)).json() == []

            # Re-invite after revoke reuses the row and works again
            await env.join(env.agent, "Finance")
            assert (await env.call("GET", "/api/wallet", env.agent, act_as=env.owner)).status_code == 200
            rows = (await env.db.execute(select(BusinessMember).where(BusinessMember.owner_id == env.owner.id))).scalars().all()
            assert len(rows) == 1
    run(go())


def test_team_manager_member_cannot_escalate():
    async def go():
        async with Env() as env:
            res = await env.call("POST", "/api/team/roles", env.owner,
                                 json={"name": "HR", "permissions": ["team:manage", "orders:view"]})
            hr_role = res.json()["id"]
            res = await env.call("POST", "/api/team/members", env.owner,
                                 json={"email": env.agent.email, "role_id": hr_role})
            token = res.json()["invite_path"].rsplit("/", 1)[-1]
            mid = (await env.call("POST", f"/api/team/invites/{token}/accept", env.agent)).json()["membership_id"]

            # Can manage the team of the owner…
            roles = await env.call("GET", "/api/team/roles", env.agent, act_as=env.owner)
            assert roles.status_code == 200 and len(roles.json()["roles"]) == 5
            # …but not grant what they don't hold, nor edit their own membership / role
            r = await env.call("POST", "/api/team/roles", env.agent, act_as=env.owner,
                               json={"name": "Rich", "permissions": ["wallet:withdraw"]})
            assert r.status_code == 403
            r = await env.call("PATCH", f"/api/team/roles/{hr_role}", env.agent, act_as=env.owner,
                               json={"permissions": ["team:manage", "orders:view", "orders:create"]})
            assert r.status_code == 403
            r = await env.call("PATCH", f"/api/team/members/{mid}", env.agent, act_as=env.owner,
                               json={"label": "boss"})
            assert r.status_code == 403
            finance = next(x["id"] for x in roles.json()["roles"] if x["name"] == "Finance")
            r = await env.call("POST", "/api/team/members", env.agent, act_as=env.owner,
                               json={"email": "x@t.local", "role_id": finance})
            assert r.status_code == 403  # Finance has wallet:view, HR doesn't
    run(go())


def test_actor_helpers_direct_calls():
    async def go():
        async with Env() as env:
            await env.join(env.agent, "Agent")
            owner_actor = await resolve_actor(env.owner, None, env.db)
            assert owner_actor.is_owner and owner_actor.permissions == {"*"}
            self_actor = await resolve_actor(env.owner, env.owner.id, env.db)
            assert self_actor.is_owner

            agent_actor = await resolve_actor(env.agent, env.owner.id, env.db)
            assert agent_actor.owner.id == env.owner.id and agent_actor.user.id == env.agent.id
            assert not agent_actor.is_owner and agent_actor.membership_id

            dep = require_permission("wallet:view")
            with pytest.raises(HTTPException) as e:
                await dep(agent_actor)
            assert e.value.status_code == 403
            assert (await require_permission("orders:create")(agent_actor)) is agent_actor

            with pytest.raises(HTTPException) as e:
                await resolve_actor(env.stranger, env.owner.id, env.db)
            assert e.value.status_code == 403

            # Legacy direct calls with a bare User still work
            assert as_actor(env.owner).owner is env.owner
            assert (await wallet.get_wallet(env.owner, env.db))["balance"] == 0
    run(go())

