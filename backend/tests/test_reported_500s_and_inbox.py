"""Regression tests for the reported 500s and the new notification inbox API.

- PUT /api/user/profile crashed on EVERY call (schema lacked offers_transportation / offers_warehousing).
- Image uploads: storage failures return a clear 503 (bucket / credentials hint) instead of a bare 500;
  phone camera types like 'image/jpg' or an empty type are accepted; HEIC gets a helpful 400.
- R2 env values pasted from the Cloudflare dashboard (bucket path in the endpoint, quotes) still work.
- Notifications: filter all / unread / read, paging, mark unread.
"""
import asyncio
import pathlib
import sys
import uuid

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from models import User, Notification  # noqa: E402
from dependencies import create_access_token  # noqa: E402
import routers.users as users_router  # noqa: E402
import routers.uploads as uploads_router  # noqa: E402
import routers.notifications as notifications_router  # noqa: E402
from services import storage_service  # noqa: E402


def run(c):
    return asyncio.run(c)


async def _env():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    u = User(id=str(uuid.uuid4()), email=f"{uuid.uuid4().hex[:6]}@t.t", password_hash="x", full_name="Ada",
             phone="08031234567", roles=["provider"], active_role="provider")
    db.add(u)
    await db.commit()
    app = FastAPI()
    for r in (users_router, uploads_router, notifications_router):
        app.include_router(r.router)

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    return engine, db, c, u, {"Authorization": f"Bearer {create_access_token({'sub': u.id})}"}


def test_profile_update_no_longer_500s():
    async def go():
        engine, db, c, u, h = await _env()
        r = await c.put("/api/user/profile", headers=h, json={"full_name": "Ada Obi", "phone": "08099998888"})
        assert r.status_code == 200, r.text
        assert r.json()["full_name"] == "Ada Obi"
        r = await c.put("/api/user/profile", headers=h, json={"offers_warehousing": True})
        assert r.status_code == 200, r.text
        assert (await c.put("/api/user/profile", headers=h, json={})).status_code == 400
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())


class _ClientError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


def test_upload_storage_errors_are_explained_not_500(monkeypatch):
    async def go():
        engine, db, c, u, h = await _env()
        for code, hint in (("NoSuchBucket", "bucket name"), ("AccessDenied", "Read & Write"),
                           ("SignatureDoesNotMatch", "R2_SECRET_ACCESS_KEY")):
            async def boom(*a, _code=code, **k):
                raise storage_service.classify_storage_error(_ClientError(_code))
            monkeypatch.setattr(storage_service, "upload_bytes", boom)
            r = await c.post("/api/uploads/image", headers=h, data={"category": "photos"},
                             files={"file": ("x.jpg", b"\xff\xd8\xff" + b"0" * 100, "image/jpeg")})
            assert r.status_code == 503 and code in r.text and hint in r.text, r.text

        async def ok(data, **k):
            return {"ref": "https://cdn.t/p.jpg", "url": "https://cdn.t/p.jpg", "key": "k", "access": "public",
                    "bytes": len(data), "content_type": k["content_type"], "capture": "upload"}
        monkeypatch.setattr(storage_service, "upload_bytes", ok)
        for ct, name in (("image/jpg", "cam.jpg"), ("application/octet-stream", "IMG_1.JPG"), ("", "photo.png")):
            r = await c.post("/api/uploads/image", headers=h, data={"category": "photos"},
                             files={"file": (name, b"\xff\xd8\xff" + b"0" * 100, ct)})
            assert r.status_code == 200, (ct, r.text)
        r = await c.post("/api/uploads/image", headers=h, data={"category": "photos"},
                         files={"file": ("a.heic", b"0" * 100, "image/heic")})
        assert r.status_code == 400 and "HEIC" in r.text
        r = await c.post("/api/uploads/image", headers=h, data={"category": "photos"},
                         files={"file": ("e.jpg", b"", "image/jpeg")})
        assert r.status_code == 400 and "empty" in r.text
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())


def test_r2_endpoint_normalisation():
    import config
    assert config._r2_endpoint("", "https://acct.r2.cloudflarestorage.com/strapq-public/") == "https://acct.r2.cloudflarestorage.com"
    assert config._r2_endpoint("https://acct.r2.cloudflarestorage.com", "") == "https://acct.r2.cloudflarestorage.com"
    assert config._r2_endpoint("acct", "") == "https://acct.r2.cloudflarestorage.com"


def test_notifications_filters_paging_and_unread():
    async def go():
        engine, db, c, u, h = await _env()
        for i in range(35):
            db.add(Notification(user_id=u.id, title=f"N{i}", body="b",
                                link="/wallet" if i % 2 else "/orders/1"))
        await db.commit()
        r = (await c.get("/api/notifications?limit=30", headers=h)).json()
        assert r["total"] == 35 and r["unread"] == 35 and len(r["items"]) == 30 and r["has_more"]
        assert {i["category"] for i in r["items"]} == {"wallet", "orders"}
        r2 = (await c.get(f"/api/notifications?limit=30&offset={r['next_offset']}", headers=h)).json()
        assert len(r2["items"]) == 5 and not r2["has_more"]
        first = r["items"][0]["id"]
        await c.post("/api/notifications/read", headers=h, json={"ids": [first]})
        read = (await c.get("/api/notifications?filter=read", headers=h)).json()
        assert [i["id"] for i in read["items"]] == [first] and read["unread"] == 34
        assert len((await c.get("/api/notifications?filter=unread&limit=100", headers=h)).json()["items"]) == 34
        await c.post("/api/notifications/unread", headers=h, json={"ids": [first]})
        assert (await c.get("/api/notifications?filter=read", headers=h)).json()["items"] == []
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())
