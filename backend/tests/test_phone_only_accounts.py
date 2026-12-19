"""Sign-up with email + WhatsApp number, or phone only ("I don't have an email") for personal senders
and unregistered businesses; log in with email or phone; one phone number = one account."""
import asyncio
import pathlib
import sys

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
import routers.auth as auth_router  # noqa: E402


def run(c):
    return asyncio.run(c)


async def _env(monkeypatch):
    async def no_dva(user, db):
        raise RuntimeError("no paystack in tests")
    monkeypatch.setattr(auth_router, "create_dva_for_user", no_dva)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    app = FastAPI()
    app.include_router(auth_router.router)

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    return engine, db, httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


def test_phone_only_signup_and_login(monkeypatch):
    async def go():
        engine, db, c = await _env(monkeypatch)
        base = {"password": "secret123", "full_name": "Ada Phone"}

        # personal sender without email → phone account
        r = await c.post("/api/auth/register", json={**base, "phone": "0803 111 2222", "no_email": True, "intended_role": "basic"})
        assert r.status_code == 200, r.text
        assert r.json()["user"]["email"] is None and r.json()["user"]["phone"] == "0803 111 2222"

        # logs in with the phone in any format
        for ident in ("08031112222", "+234 803 111 2222", "2348031112222"):
            r = await c.post("/api/auth/login", json={"email": ident, "password": "secret123"})
            assert r.status_code == 200, (ident, r.text)
        assert (await c.post("/api/auth/login", json={"email": "08031112222", "password": "wrong"})).status_code == 401

        # same phone again → refused (one number = one account)
        r = await c.post("/api/auth/register", json={**base, "email": "ada@x.com", "phone": "+2348031112222", "intended_role": "merchant"})
        assert r.status_code == 400 and "phone" in r.text.lower()

        # unregistered business (sole proprietor) may skip email; registered business / driver may not
        r = await c.post("/api/auth/register", json={**base, "phone": "08032223333", "no_email": True,
                                                     "intended_role": "merchant", "business_structure": "sole_proprietor"})
        assert r.status_code == 200, r.text
        r = await c.post("/api/auth/register", json={**base, "phone": "08033334444", "no_email": True,
                                                     "intended_role": "merchant", "business_structure": "limited_company"})
        assert r.status_code == 422
        r = await c.post("/api/auth/register", json={**base, "phone": "08034445555", "no_email": True, "intended_role": "driver"})
        assert r.status_code == 422
        # no email and no tick → refused
        r = await c.post("/api/auth/register", json={**base, "phone": "08035556666", "intended_role": "basic"})
        assert r.status_code == 422

        # email + WhatsApp number, login by either
        r = await c.post("/api/auth/register", json={**base, "email": "Bola@X.com", "phone": "08036667777", "intended_role": "basic"})
        assert r.status_code == 200, r.text
        assert (await c.post("/api/auth/login", json={"email": "bola@x.com", "password": "secret123"})).status_code == 200
        assert (await c.post("/api/auth/login", json={"email": "0803 666 7777", "password": "secret123"})).status_code == 200

        # bad phone
        r = await c.post("/api/auth/register", json={**base, "email": "c@x.com", "phone": "123", "intended_role": "basic"})
        assert r.status_code == 422
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())


def test_profile_phone_unique_and_phone_only_can_add_email(monkeypatch):
    import routers.users as users_router

    async def go():
        engine, db, c = await _env(monkeypatch)
        c._transport.app.include_router(users_router.router)  # type: ignore[attr-defined]
        base = {"password": "secret123", "full_name": "P"}
        a = (await c.post("/api/auth/register", json={**base, "phone": "08040000001", "no_email": True, "intended_role": "basic"})).json()
        b = (await c.post("/api/auth/register", json={**base, "email": "b@x.com", "phone": "08040000002", "intended_role": "basic"})).json()
        ha = {"Authorization": f"Bearer {a['access_token']}"}
        hb = {"Authorization": f"Bearer {b['access_token']}"}
        # can't take someone else's number
        r = await c.put("/api/user/profile", headers=hb, json={"phone": "0804 000 0001"})
        assert r.status_code == 400 and "phone" in r.text.lower()
        # phone-only user can't change the number they log in with until they add an email
        assert (await c.put("/api/user/profile", headers=ha, json={"phone": "08040000003"})).status_code == 400
        r = await c.put("/api/user/profile", headers=ha, json={"email": "a@x.com", "business_name": ""})
        assert r.status_code == 200 and r.json()["email"] == "a@x.com" and r.json()["business_name"] is None, r.text
        assert (await c.post("/api/auth/login", json={"email": "a@x.com", "password": "secret123"})).status_code == 200
        # an existing email isn't replaced through the profile
        r = await c.put("/api/user/profile", headers=hb, json={"email": "new@x.com", "full_name": "Bee"})
        assert r.status_code == 200 and r.json()["email"] == "b@x.com"
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())
