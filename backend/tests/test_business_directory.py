"""Business pages (owner edit after verification, social links, share link) and the directory."""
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
from models import User, Asset, LogisticsPartner  # noqa: E402
from dependencies import create_access_token  # noqa: E402
import routers.business as business_router  # noqa: E402
from services.business_profile import normalize_social_links  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def h(u):
    return {"Authorization": f"Bearer {create_access_token({'sub': u.id})}"}


def _user(name, role="merchant", verified=True, **kw):
    uid = str(uuid.uuid4())
    fields = dict(id=uid, email=f"{uid[:8]}@b.t", password_hash="x", full_name="Owner " + name, phone="0803" + uid[:7],
                  roles=[role], active_role=role, business_name=name,
                  business_slug=name.lower().replace(" ", "-") if name else None,
                  verification_status="verified" if verified else "pending")
    fields.update(kw)
    return User(**fields)


async def _env():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    app = FastAPI()
    app.include_router(business_router.router)

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    return engine, db, httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


def test_social_link_normalisation():
    out = normalize_social_links({"instagram": "@ade_shop", "twitter": "https://twitter.com/ade",
                                  "whatsapp": "0803 123 4567", "facebook": ""})
    assert out == {"instagram": "https://instagram.com/ade_shop", "x": "https://twitter.com/ade",
                   "whatsapp": "https://wa.me/2348031234567"}
    for bad in ({"instagram": "https://evil.com/x"}, {"myspace": "@me"}, {"whatsapp": "12"}):
        try:
            normalize_social_links(bad)
            assert False, bad
        except Exception as e:
            assert getattr(e, "status_code", None) == 422


def test_owner_edits_only_after_verification_and_public_page_shows_links():
    async def go():
        engine, db, c = await _env()
        shop = _user("Ade Shop", business_slug=None)
        pending = _user("Wait Co", verified=False)
        db.add_all([shop, pending])
        await db.commit()

        me = (await c.get("/api/business/me", headers=h(shop))).json()
        assert me["business_slug"] == "ade-shop" and me["share_url"].endswith("/biz/ade-shop") and me["can_edit"]
        r = await c.put("/api/business/me", headers=h(shop), json={
            "business_description": "Shoes & bags", "business_website": "adeshop.ng",
            "social_links": {"instagram": "@adeshop", "whatsapp": "08031234567"}})
        assert r.status_code == 200, r.text
        assert r.json()["business_website"] == "https://adeshop.ng"

        assert (await c.put("/api/business/me", headers=h(pending), json={"social_links": {"x": "@w"}})).status_code == 403
        assert (await c.get("/api/business/me", headers=h(pending))).json()["can_edit"] is False

        page = (await c.get("/api/business/ade-shop")).json()
        assert page["social_links"]["instagram"] == "https://instagram.com/adeshop"
        assert page["share_url"].endswith("/biz/ade-shop")
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())


def test_directory_search_and_multi_select_filters():
    async def go():
        engine, db, c = await _env()
        me = _user("Searcher", role="basic", business_name=None, business_slug=None)
        shop = _user("Ade Shop", business_type="retail", business_state="Lagos")
        farm = _user("Green Farm", business_type="agriculture", business_state="Oyo")
        haul = _user("Fast Haulage", role="provider", business_type="haulage", offers_transportation=True)
        store = _user("Cool Store", role="provider", business_type="cold_storage")
        hidden = _user("Unverified Ltd", verified=False)
        db.add_all([me, shop, farm, haul, store, hidden])
        await db.flush()
        db.add(Asset(owner_id=store.id, name="Cold room", asset_type="cold_storage", status="available",
                     vetting_status="virtually_vetted"))
        await db.commit()

        names = lambda r: sorted(x["business_name"] for x in r.json()["results"])  # noqa: E731
        r = await c.get("/api/business/directory", headers=h(me))
        assert names(r) == ["Ade Shop", "Cool Store", "Fast Haulage", "Green Farm"]       # unverified hidden
        r = await c.get("/api/business/directory?categories=logistics,storage", headers=h(me))
        assert names(r) == ["Cool Store", "Fast Haulage"]
        r = await c.get("/api/business/directory?categories=business&business_types=retail,agriculture", headers=h(me))
        assert names(r) == ["Ade Shop", "Green Farm"]
        r = await c.get("/api/business/directory?q=farm&state=Oyo", headers=h(me))
        assert names(r) == ["Green Farm"]
        store_card = next(x for x in (await c.get("/api/business/directory", headers=h(me))).json()["results"]
                          if x["business_name"] == "Cool Store")
        assert store_card["categories"] == ["storage"]
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())


def test_directory_pages_20_at_a_time_and_caches():
    async def go():
        engine, db, c = await _env()
        me = _user("Searcher", role="basic", business_name=None, business_slug=None)
        shops = [_user(f"Shop {i:02d}", business_type="retail") for i in range(25)]
        db.add_all([me, *shops])
        await db.commit()

        p1 = (await c.get("/api/business/directory", headers=h(me))).json()
        assert p1["total"] == 25 and len(p1["results"]) == 20 and p1["has_more"] and p1["next_offset"] == 20
        p2 = (await c.get("/api/business/directory?offset=20", headers=h(me))).json()
        assert len(p2["results"]) == 5 and not p2["has_more"] and p2["next_offset"] is None
        names = [x["business_name"] for x in p1["results"] + p2["results"]]
        assert names == sorted(names) and len(set(names)) == 25          # stable order, no repeats
        assert (await c.get("/api/business/directory?limit=50", headers=h(me))).status_code == 422

        # owners see themselves flagged; cache is shared but the flag is per viewer
        own = (await c.get("/api/business/directory", headers=h(shops[0]))).json()["results"]
        assert [x["is_you"] for x in own].count(True) == 1
        await c.aclose(); await db.close(); await engine.dispose()
    run(go())
