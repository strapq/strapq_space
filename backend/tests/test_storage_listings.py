"""
Storage listings marketplace (launch Phase 1):
  - storage-only providers, listing completeness (>= 5 photos)
  - admin review before a listing is visible in the marketplace (and re-review on material edits)
  - renter requests space (monthly / yearly), owner accepts -> price fixed
  - renter pays rent + strapQ 3% fee from wallet; owner credited the full rent; address/contacts
    revealed only after payment; renewals extend paid_until
  - legacy owner subscription (STORAGE_OWNER_SUBSCRIPTION_ENABLED, off by default)

Run:  python -m pytest tests/test_storage_listings.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timezone, timedelta

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from models import User, Asset, StorageSubscription, StorageRequest, WalletTransaction  # noqa: E402
import dependencies  # noqa: E402
from dependencies import create_access_token  # noqa: E402
import routers.storage_listings as storage  # noqa: E402
import routers.admin_storage as admin_storage  # noqa: E402
import routers.auth as auth  # noqa: E402
from services import storage_billing as billing  # noqa: E402

from services import storage_service  # noqa: E402


def cam_refs(owner_id: str, tag: str, n: int = 5, capture: str = "cam") -> list[str]:
    """Public photo refs as issued by POST /api/uploads/image (capture=camera → cam_ prefix)."""
    return [storage_service._ref_for(f"{owner_id}/photos/{capture}_{tag}{i}.jpg", private=False) for i in range(n)]


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def noop(*a, **kw):
        return None

    async def no_email(*a, **kw):
        return False
    monkeypatch.setattr(dependencies, "notify_user", noop)
    monkeypatch.setattr(storage, "notify_user", noop)
    monkeypatch.setattr(admin_storage, "notify_user", noop)
    import notifications
    monkeypatch.setattr(notifications, "send_email", no_email)


@pytest.fixture
def owner_subscription(monkeypatch):
    """Turn the legacy owner-subscription model back on for the tests that cover it."""
    monkeypatch.setattr(storage, "STORAGE_OWNER_SUBSCRIPTION_ENABLED", True)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="User " + uid[:4],
             phone="0800" + uid[:6], roles=["merchant"], active_role="merchant", wallet_balance=0)
    d.update(kw)
    return User(**d)


def listing_json(**kw):
    d = dict(name="Ikeja Warehouse A", asset_type="warehouse",
             description="Dry, secure warehouse close to the Lagos-Ibadan expressway, 24/7 guards.",
             address="12 Industrial Ave", city="Ikeja", state="Lagos", floor_area_sqm=400,
             rental_mode="full", price_per_month=350000, storage_category="non_agricultural",
             perishable_type="non_perishable", features=["CCTV"],
             storage_types=["dry"], facilities=["cctv", "security_24_7"], vehicle_access=["van", "truck"])
    d.update(kw)
    return d


class Env:
    async def __aenter__(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)()
        app = FastAPI()
        app.include_router(storage.router)
        app.include_router(admin_storage.router)

        async def _get_db():
            yield self.db
        app.dependency_overrides[get_db] = _get_db
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.owner = _user(roles=["provider"], active_role="provider", business_name="Ade Storage",
                           offers_warehousing=True, verification_status="verified")
        self.biz = _user(business_name="Shoe Hub")
        self.biz2 = _user(business_name="Rice Co")
        self.biz3 = _user(business_name="Phone Plaza")
        self.admin = _user(roles=["admin"], active_role="admin")
        self.db.add_all([self.owner, self.biz, self.biz2, self.biz3, self.admin])
        await self.db.commit()
        self.out = cam_refs(self.owner.id, "out")
        self.inn = cam_refs(self.owner.id, "in")
        return self

    def photos(self, version: str = "") -> dict:
        return {"photos_outside": cam_refs(self.owner.id, f"out{version}"),
                "photos_inside": cam_refs(self.owner.id, f"in{version}")}

    async def __aexit__(self, *exc):
        await self.client.aclose()
        await self.db.close()
        await self.engine.dispose()

    async def call(self, method, url, user=None, **kw):
        headers = {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"} if user else {}
        return await self.client.request(method, url, headers=headers, **kw)

    async def review(self, lid, action="approve", notes=None):
        return await self.call("POST", f"/api/admin/storage-listings/{lid}/review", self.admin,
                               json={"action": action, "notes": notes})

    async def published(self, approve=True, **kw):
        res = await self.call("POST", "/api/storage/listings", self.owner,
                              json={**listing_json(**kw), **self.photos(), "publish": True})
        assert res.status_code == 200, res.text
        lid = res.json()["id"]
        if approve:
            r = await self.review(lid)
            assert r.status_code == 200, r.text
        return lid

    async def request(self, lid, user, **kw):
        res = await self.call("POST", f"/api/storage/listings/{lid}/requests", user,
                              json={"goods_description": "200 cartons of shoes", "space_sqm": 50, **kw})
        assert res.status_code == 200, res.text
        return res.json()["id"]

    async def wallet(self, amount, user=None):
        u = user or self.owner
        u.wallet_balance = amount
        await self.db.commit()

    async def reload(self):
        for u in (self.owner, self.biz, self.biz2, self.biz3):
            await self.db.refresh(u)

    async def browse_count(self):
        return (await self.call("GET", "/api/storage/browse")).json()["count"]


def test_provider_registration_is_storage_only(monkeypatch):
    monkeypatch.setattr(auth, "feature_flags", lambda: {"providers": False, "storage_listings": True})
    auth.ensure_provider_allowed(True)          # storage owner: allowed
    with pytest.raises(HTTPException) as e:
        auth.ensure_provider_allowed(False)     # transport-only: coming soon
    assert e.value.status_code == 403 and e.value.detail["code"] == "feature_disabled"
    monkeypatch.setattr(auth, "feature_flags", lambda: {"providers": True, "storage_listings": False})
    auth.ensure_provider_allowed(False)         # Phase 2: everyone


def test_listing_needs_details_and_five_photos_before_publishing():
    async def go():
        async with Env() as env:
            # Non-providers can't list
            r = await env.call("POST", "/api/storage/listings", env.biz, json=listing_json())
            assert r.status_code == 403

            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**listing_json(description="short"), "photos_outside": env.out[:3]})
            assert r.status_code == 200
            draft = r.json()
            assert draft["status"] == "draft" and not draft["published"]
            assert any(m.startswith("photos of the outside") for m in draft["missing"])
            assert any(m.startswith("photos of the inside") for m in draft["missing"])
            assert any(m.startswith("description") for m in draft["missing"])

            r = await env.call("PUT", f"/api/storage/listings/{draft['id']}", env.owner, json={"publish": True})
            assert r.status_code == 422 and r.json()["detail"]["code"] == "listing_incomplete"

            # Not visible while a draft
            assert await env.browse_count() == 0

            r = await env.call("PUT", f"/api/storage/listings/{draft['id']}", env.owner,
                               json={**env.photos(), "description": listing_json()["description"], "publish": True})
            assert r.status_code == 200 and r.json()["published"] and r.json()["missing"] == []

            # Shared space must be priced per m²
            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**listing_json(rental_mode="shared_slot", price_per_month=None), **env.photos(), "publish": True})
            assert r.status_code == 422
            # Cold storage needs a temperature range
            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**listing_json(asset_type="cold_storage"), **env.photos(), "publish": True})
            assert r.status_code == 422

            # Published but not yet reviewed → still hidden from the marketplace
            assert await env.browse_count() == 0
            mine = (await env.call("GET", "/api/storage/listings/mine", env.owner)).json()["listings"]
            assert len(mine) == 1 and mine[0]["live"] is False
            assert mine[0]["subscription"] is None          # owner subscription is off by default

            assert (await env.review(draft["id"])).status_code == 200
            browse = (await env.call("GET", "/api/storage/browse", params={"state": "lagos"})).json()
            assert browse["count"] == 1
            item = browse["listings"][0]
            assert "address" not in item and item["provider"]["business_name"] == "Ade Storage"
            detail = (await env.call("GET", f"/api/storage/browse/{item['id']}")).json()
            assert detail["photos"] == env.photos()["photos_outside"] + env.photos()["photos_inside"]
            assert detail["storage_types"] == ["dry"] and "CCTV" in detail["facility_labels"]
            assert detail["vehicle_access"] == ["van", "truck"]
    run(go())


def test_admin_review_gates_marketplace_visibility():
    async def go():
        async with Env() as env:
            lid = await env.published(approve=False)
            queue = (await env.call("GET", "/api/admin/storage-listings", env.admin)).json()
            assert [x["id"] for x in queue["listings"]] == [lid]
            # Only admins can review
            assert (await env.call("POST", f"/api/admin/storage-listings/{lid}/review", env.owner,
                                   json={"action": "approve"})).status_code == 403
            # Unverified owner can't be approved
            env.owner.verification_status = "pending"
            await env.db.commit()
            assert (await env.review(lid)).status_code in (400, 409, 422)
            await env.reload()
            env.owner.verification_status = "verified"
            await env.db.commit()

            assert (await env.review(lid, "reject", "Photos are blurry")).status_code == 200
            assert await env.browse_count() == 0
            # Requests to unapproved listings are refused
            r = await env.call("POST", f"/api/storage/listings/{lid}/requests", env.biz,
                               json={"goods_description": "200 cartons"})
            assert r.status_code == 404

            # Owner fixes and republishes → back in the queue → approve → live
            r = await env.call("PUT", f"/api/storage/listings/{lid}", env.owner,
                               json={**env.photos("v2"), "publish": True})
            assert r.status_code == 200, r.text
            assert (await env.review(lid)).status_code == 200
            assert await env.browse_count() == 1

            # A material edit (photos) after approval sends it back to review
            r = await env.call("PUT", f"/api/storage/listings/{lid}", env.owner,
                               json=env.photos("v3"))
            assert r.status_code == 200
            assert await env.browse_count() == 0
            assert (await env.review(lid)).status_code == 200

            # Suspension hides it immediately
            assert (await env.review(lid, "suspend", "Complaint under investigation")).status_code == 200
            assert await env.browse_count() == 0
            # Reinstating sends it back to the review queue; approval makes it live again
            assert (await env.review(lid, "reinstate")).status_code == 200
            assert await env.browse_count() == 0
            assert (await env.review(lid)).status_code == 200
            assert await env.browse_count() == 1
    run(go())


def test_rent_flow_renter_pays_rent_plus_3pct_owner_gets_rent():
    async def go():
        async with Env() as env:
            lid = await env.published()          # ₦350,000 / month, whole space

            rid = await env.request(lid, env.biz, billing_period="yearly")
            sent = (await env.call("GET", "/api/storage/requests/sent", env.biz)).json()["requests"][0]
            assert sent["owner"] == {"business_name": "Ade Storage"} and sent["listing"]["address"] is None
            received = (await env.call("GET", "/api/storage/requests/received", env.owner)).json()["requests"][0]
            assert "phone" not in received["requester"] and "billing" not in received

            # Owner accepts: no charge to the owner, yearly price fixed on the request
            acc = await env.call("POST", f"/api/storage/requests/{rid}/accept", env.owner)
            assert acc.status_code == 200, acc.text
            assert acc.json()["charged"] == 0 and acc.json()["status"] == "accepted"
            assert acc.json()["payment"]["rent_per_period"] == 350000 * 12
            assert "platform_fee" not in acc.json()["payment"]           # owner sees the rent only
            # Contacts still hidden until the renter pays
            assert "phone" not in acc.json()["requester"]
            sent = (await env.call("GET", "/api/storage/requests/sent", env.biz)).json()["requests"][0]
            assert sent["listing"]["address"] is None and "phone" not in (sent["owner"] or {})

            q = (await env.call("GET", f"/api/storage/requests/{rid}/quote", env.biz)).json()
            assert q["rent"] == 4200000 and q["platform_fee"] == 126000 and q["total"] == 4326000

            # Wallet too low → 402 with the shortfall
            await env.wallet(1000000, env.biz)
            denied = await env.call("POST", f"/api/storage/requests/{rid}/pay", env.biz, json={"periods": 1})
            assert denied.status_code == 402
            assert denied.json()["detail"]["code"] == "insufficient_wallet"
            assert denied.json()["detail"]["shortfall"] == 3326000
            await env.reload()

            await env.wallet(5000000, env.biz)
            paid = await env.call("POST", f"/api/storage/requests/{rid}/pay", env.biz, json={"periods": 1})
            assert paid.status_code == 200, paid.text
            body = paid.json()
            assert body["payment"]["total"] == 4326000 and body["request"]["status"] == "active"
            assert body["request"]["listing"]["address"] == "12 Industrial Ave"
            assert body["request"]["owner"]["phone"] == env.owner.phone

            await env.reload()
            assert env.biz.wallet_balance == 5000000 - 4326000
            assert env.owner.wallet_balance == 4200000
            txs = (await env.db.execute(select(WalletTransaction))).scalars().all()
            types = sorted((t.transaction_type, t.amount) for t in txs)
            assert types == [("storage_rent_income", 4200000), ("storage_rent_payment", -4326000)]

            # Owner now sees the renter's contacts
            received = (await env.call("GET", "/api/storage/requests/received", env.owner)).json()["requests"][0]
            assert received["requester"]["phone"] and received["status"] == "active"

            # Renewal extends paid_until by another year
            r = (await env.db.execute(select(StorageRequest).where(StorageRequest.id == rid))).scalar_one()
            before = r.paid_until if r.paid_until.tzinfo else r.paid_until.replace(tzinfo=timezone.utc)
            await env.wallet(4326000, env.biz)
            again = await env.call("POST", f"/api/storage/requests/{rid}/pay", env.biz, json={"periods": 1})
            assert again.status_code == 200, again.text
            after = datetime.fromisoformat(again.json()["payment"]["paid_until"])
            assert (after - before).days == 365

            # Yearly: max 5 periods at a time
            bad = await env.call("POST", f"/api/storage/requests/{rid}/pay", env.biz, json={"periods": 6})
            assert bad.status_code == 422
    run(go())


def test_pay_rules():
    async def go():
        async with Env() as env:
            lid = await env.published()
            rid = await env.request(lid, env.biz)                       # monthly by default
            # Nothing to pay before acceptance; only the renter can pay
            assert (await env.call("GET", f"/api/storage/requests/{rid}/quote", env.biz)).status_code == 409
            assert (await env.call("POST", f"/api/storage/requests/{rid}/pay", env.biz,
                                   json={"periods": 1})).status_code == 409
            await env.reload()  # the 409 rolled back the shared test session
            biz2_id = env.biz2.id
            await env.call("POST", f"/api/storage/requests/{rid}/accept", env.owner)
            other = await env.db.get(User, biz2_id)
            assert (await env.call("POST", f"/api/storage/requests/{rid}/pay", other,
                                   json={"periods": 1})).status_code == 404
            q = (await env.call("GET", f"/api/storage/requests/{rid}/quote", env.biz,
                                params={"periods": 3})).json()
            assert q["billing_period"] == "monthly" and q["rent"] == 1050000 and q["platform_fee"] == 31500
    run(go())


def test_owner_subscription_model_when_enabled(owner_subscription):
    async def go():
        async with Env() as env:
            lid = await env.published()

            r1 = await env.request(lid, env.biz)
            received = (await env.call("GET", "/api/storage/requests/received", env.owner)).json()["requests"][0]
            assert received["billing"]["next_accept_requires_payment"] is False

            # 1st customer: free, starts the free month
            acc = await env.call("POST", f"/api/storage/requests/{r1}/accept", env.owner)
            assert acc.status_code == 200, acc.text
            assert acc.json()["charged"] == 0 and acc.json()["subscription"]["status"] == "trial"

            # 2nd customer inside the free month: needs ₦5,000 — wallet empty → 402
            r2 = await env.request(lid, env.biz2)
            received = (await env.call("GET", "/api/storage/requests/received", env.owner,
                                       params={"status": "pending"})).json()["requests"][0]
            assert received["billing"]["next_accept_fee"] == 5000
            denied = await env.call("POST", f"/api/storage/requests/{r2}/accept", env.owner)
            assert denied.status_code == 402
            assert denied.json()["detail"]["code"] == "subscription_required"
            assert denied.json()["detail"]["shortfall"] == 5000
            await env.reload()  # the 402 rolled back the shared test session

            await env.wallet(6000)
            ok = await env.call("POST", f"/api/storage/requests/{r2}/accept", env.owner)
            assert ok.status_code == 200 and ok.json()["charged"] == 5000
            assert ok.json()["subscription"]["status"] == "active"
            await env.db.refresh(env.owner)
            assert env.owner.wallet_balance == 1000
            tx = (await env.db.execute(select(WalletTransaction).where(
                WalletTransaction.transaction_type == "storage_subscription"))).scalars().all()
            assert len(tx) == 1 and tx[0].amount == -5000

            # 3rd customer in the paid month: no extra charge
            r3 = await env.request(lid, env.biz3)
            ok = await env.call("POST", f"/api/storage/requests/{r3}/accept", env.owner)
            assert ok.json()["charged"] == 0
    run(go())


def test_owner_subscription_free_month_ending_and_small_fee(owner_subscription):
    async def go():
        async with Env() as env:
            lid = await env.published(asset_type="mini_storage", floor_area_sqm=60, price_per_month=40000)
            r1 = await env.request(lid, env.biz)
            await env.call("POST", f"/api/storage/requests/{r1}/accept", env.owner)

            sub = (await env.db.execute(select(StorageSubscription))).scalar_one()
            sub.free_until = datetime.now(timezone.utc) - timedelta(days=1)
            await env.db.commit()
            state = (await env.call("GET", f"/api/storage/listings/{lid}/subscription", env.owner)).json()
            assert state["status"] == "due" and state["monthly_fee"] == 2000

            await env.wallet(2000)
            r2 = await env.request(lid, env.biz2)
            ok = await env.call("POST", f"/api/storage/requests/{r2}/accept", env.owner)
            assert ok.status_code == 200 and ok.json()["charged"] == 2000

            # Renew early extends from the current paid_until
            await env.wallet(2000)
            before = datetime.fromisoformat(ok.json()["subscription"]["paid_until"])
            ren = await env.call("POST", f"/api/storage/listings/{lid}/subscription/renew", env.owner)
            after = datetime.fromisoformat(ren.json()["subscription"]["paid_until"])
            assert ren.json()["charged"] == 2000 and (after - before).days == 30
    run(go())


def test_request_rules():
    async def go():
        async with Env() as env:
            lid = await env.published()
            own = await env.call("POST", f"/api/storage/listings/{lid}/requests", env.owner,
                                 json={"goods_description": "my stuff"})
            assert own.status_code == 400
            too_big = await env.call("POST", f"/api/storage/listings/{lid}/requests", env.biz,
                                     json={"goods_description": "lots", "space_sqm": 5000})
            assert too_big.status_code == 422
            rid = await env.request(lid, env.biz)
            dup = await env.call("POST", f"/api/storage/listings/{lid}/requests", env.biz,
                                 json={"goods_description": "again"})
            assert dup.status_code == 409
            # Only the owner can accept; requester can cancel
            assert (await env.call("POST", f"/api/storage/requests/{rid}/accept", env.biz)).status_code == 404
            assert (await env.call("POST", f"/api/storage/requests/{rid}/cancel", env.biz)).json()["status"] == "cancelled"
            assert (await env.call("POST", f"/api/storage/requests/{rid}/accept", env.owner)).status_code == 409

            rid2 = await env.request(lid, env.biz2)
            dec = await env.call("POST", f"/api/storage/requests/{rid2}/decline", env.owner, json={"reason": "Full"})
            assert dec.json()["status"] == "declined"

            # Unpublished listings can't be requested
            await env.call("PUT", f"/api/storage/listings/{lid}", env.owner, json={"publish": False})
            r = await env.call("POST", f"/api/storage/listings/{lid}/requests", env.biz3,
                               json={"goods_description": "x" * 5})
            assert r.status_code == 404
    run(go())


def test_fee_table():
    assert billing.monthly_fee("warehouse") == 5000
    assert billing.monthly_fee("cold_storage") == 5000
    assert billing.monthly_fee("fulfillment_centre") == 5000
    assert billing.monthly_fee("dark_store") == 2000
    assert billing.monthly_fee("mini_storage") == 2000


def test_listing_photos_are_camera_only_and_details_validated():
    async def go():
        async with Env() as env:
            base = listing_json()
            # Gallery uploads (up_ prefix) are refused
            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**base, "photos_outside": cam_refs(env.owner.id, "g", capture="up")})
            assert r.status_code == 422 and "camera" in r.text
            # Someone else's photos are refused
            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**base, "photos_inside": cam_refs(env.biz.id, "x")})
            assert r.status_code == 422
            # Unknown storage type / facility are refused
            r = await env.call("POST", "/api/storage/listings", env.owner, json={**base, "storage_types": ["lava"]})
            assert r.status_code == 422
            r = await env.call("POST", "/api/storage/listings", env.owner, json={**base, "facilities": ["helipad"]})
            assert r.status_code == 422
            # Cold / climate-controlled zones need a temperature range; vehicle access is required
            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**base, **env.photos(), "storage_types": ["dry", "cold"], "publish": True})
            assert r.status_code == 422 and "temperature" in r.text
            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**base, **env.photos(), "vehicle_access": [], "publish": True})
            assert r.status_code == 422 and "vehicle access" in r.text
            # Current location instead of a typed address is fine
            r = await env.call("POST", "/api/storage/listings", env.owner,
                               json={**base, **env.photos(), "address": "", "lat": 6.6, "lng": 3.35,
                                     "storage_types": ["dry", "hazmat"], "vehicle_access": ["keke", "truck"],
                                     "publish": True})
            assert r.status_code == 200, r.text
            assert r.json()["vehicle_access"] == ["tricycle", "truck"] and r.json()["missing"] == []
    run(go())


def test_browse_filters_by_storage_type_facility_and_vehicle():
    async def go():
        async with Env() as env:
            dry = await env.published(name="Dry Shed")
            cold = await env.published(name="Cold Room", storage_types=["cold"], temp_min_c=-18, temp_max_c=4,
                                       facilities=["cctv", "fire_fighting"], vehicle_access=["reefer_truck"])
            names = lambda res: sorted(x["name"] for x in res.json()["listings"])  # noqa: E731
            r = await env.call("GET", "/api/storage/browse", params={"storage_type": "cold"})
            assert names(r) == ["Cold Room"]
            r = await env.call("GET", "/api/storage/browse", params={"facility": ["cctv", "fire_fighting"]})
            assert names(r) == ["Cold Room"]
            r = await env.call("GET", "/api/storage/browse", params={"vehicle": "truck"})
            assert names(r) == ["Dry Shed"]
            r = await env.call("GET", "/api/storage/browse")
            assert names(r) == ["Cold Room", "Dry Shed"]
            assert dry and cold
    run(go())
