"""
KYC v2 (camera-only rules per profile), admin review with checklist + audit log, super admin
team management, the support issue desk, and the live order view + order chat.

Run:  python -m pytest tests/test_kyc_admin_support.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text, inspect as sa_inspect
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from models import User, Order, AdminAuditLog  # noqa: E402
import dependencies  # noqa: E402
from dependencies import create_access_token  # noqa: E402
from services import storage_service  # noqa: E402
import routers.verification as verification  # noqa: E402
import routers.admin_verification as admin_verification  # noqa: E402
import routers.admin_team as admin_team  # noqa: E402
import routers.support as support  # noqa: E402
import routers.chat as chat  # noqa: E402
import routers.order_live as order_live  # noqa: E402


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def noop(*a, **kw):
        return None

    async def no_email(*a, **kw):
        return False
    for mod in (dependencies, admin_verification, admin_team, support, chat):
        monkeypatch.setattr(mod, "notify_user", noop, raising=False)
    import notifications
    monkeypatch.setattr(notifications, "send_email", no_email)


def ref(user_id, category, tag, capture="cam", ext="jpg"):
    """A private ref exactly as POST /api/uploads/* issues it."""
    return storage_service._ref_for(f"{user_id}/{category}/{capture}_{tag}.{ext}", private=True)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="Ada Obi",
             phone="0800" + uid[:6], roles=["merchant"], active_role="merchant", wallet_balance=0,
             verification_status="pending")
    d.update(kw)
    return User(**d)


class Env:
    async def __aenter__(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)()
        app = FastAPI()
        for r in (verification, admin_verification, admin_team, support, chat, order_live):
            app.include_router(r.router)

        async def _get_db():
            yield self.db
        app.dependency_overrides[get_db] = _get_db
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.super = _user(roles=["merchant", "admin", "super_admin"], email="owner@strapq.ng")
        self.admin = _user(roles=["merchant", "admin"], email="ops@strapq.ng")
        self.biz = _user(business_name="Shoe Hub")
        self.driver = _user(roles=["driver"], active_role="driver", driver_type="independent")
        self.stranger = _user(roles=["basic"], active_role="basic")
        self.db.add_all([self.super, self.admin, self.biz, self.driver, self.stranger])
        await self.db.commit()
        return self

    async def __aexit__(self, *exc):
        await self.client.aclose()
        await self.db.close()
        await self.engine.dispose()

    async def call(self, method, url, user=None, **kw):
        # identity works even when a 4xx rolled back the shared session (no lazy load)
        uid = sa_inspect(user).identity[0] if user is not None else None
        headers = {"Authorization": f"Bearer {create_access_token({'sub': uid})}"} if user else {}
        return await self.client.request(method, url, headers=headers, **kw)

    async def reload(self, *users):
        for u in users:
            await self.db.refresh(u)


# ── KYC rules ─────────────────────────────────────────────────────────────────

def test_requirements_per_profile():
    async def go():
        async with Env() as env:
            r = (await env.call("GET", "/api/verification/requirements", env.biz, params={"registered": False})).json()
            assert r["profile"] == "business_unregistered" and r["asks_registered"]
            f = {x["key"]: x for x in r["fields"]}
            assert list(f) == ["owner_name", "nin_number", "nin_front", "nin_back", "selfie"]
            assert all(f[k]["capture"] == "camera" for k in ("nin_front", "nin_back", "selfie"))

            r = (await env.call("GET", "/api/verification/requirements", env.biz, params={"registered": True})).json()
            f = {x["key"]: x for x in r["fields"]}
            assert r["profile"] == "business_registered"
            assert f["nin_front"]["capture"] == "camera_or_upload" and f["cac_doc"]["capture"] == "camera_or_upload"
            assert "selfie" not in f and f["cac_number"]["required"]

            r = (await env.call("GET", "/api/verification/requirements", env.driver)).json()
            f = {x["key"]: x for x in r["fields"]}
            assert r["profile"] == "driver" and not r["asks_registered"]
            assert {"legal_first_name", "legal_last_name", "licence_doc", "selfie"} <= set(f)
            assert not f["vehicle_reg_doc"]["required"] and not f["bvn"]["required"]
            assert all(x["capture"] == "camera" for x in f.values() if x.get("capture"))

            prov = _user(roles=["provider"], active_role="provider")
            env.db.add(prov)
            await env.db.commit()
            for reg, profile in ((True, "provider_registered"), (False, "provider_unregistered")):
                r = (await env.call("GET", "/api/verification/requirements", prov, params={"registered": reg})).json()
                f = {x["key"]: x for x in r["fields"]}
                assert r["profile"] == profile and "selfie" in f
                assert all(x["capture"] == "camera" for x in f.values() if x.get("capture"))
                assert ("cac_doc" in f) == reg

            r = (await env.call("GET", "/api/verification/requirements", env.stranger)).json()
            assert r["profile"] == "personal" and r["fields"] == [] and not r["required"]
    run(go())


def test_unregistered_business_needs_live_camera_photos():
    async def go():
        async with Env() as env:
            u = env.biz
            uid, other = u.id, env.driver.id
            good = {"registered": False, "owner_name": "Ada Obi", "nin_number": "123 4567 8901",
                    "nin_front": ref(u.id, "nin", "f"), "nin_back": ref(u.id, "nin", "b"),
                    "selfie": ref(u.id, "selfies", "s")}
            # gallery upload for a camera-only field
            r = await env.call("POST", "/api/verification/submit", u, json={**good, "nin_front": ref(uid, "nin", "f", "up")})
            assert r.status_code == 422 and "camera" in r.json()["detail"]["message"]
            # another account's file
            r = await env.call("POST", "/api/verification/submit", u, json={**good, "selfie": ref(other, "selfies", "s")})
            assert r.status_code == 422 and "your account" in r.json()["detail"]["message"]
            # single-word name, short NIN
            r = await env.call("POST", "/api/verification/submit", u, json={**good, "owner_name": "Ada", "nin_number": "123"})
            assert r.status_code == 422 and len(r.json()["detail"]["problems"]) == 2
            r = await env.call("POST", "/api/verification/submit", u, json=good)
            assert r.status_code == 200, r.text
            u = await env.db.get(User, uid)
            await env.reload(u)
            assert u.verification_status == "under_review" and u.kyc_profile == "business_unregistered"
            assert u.business_registered is False and u.nin_number == "12345678901" and u.selfie_liveness_passed
            # can't resubmit while under review
            assert (await env.call("POST", "/api/verification/submit", u, json=good)).status_code == 409
    run(go())


def test_registered_business_may_upload_documents():
    async def go():
        async with Env() as env:
            u = env.biz
            body = {"registered": True, "owner_name": "Ada Obi Ventures Director", "nin_number": "12345678901",
                    "nin_front": ref(u.id, "nin", "slip", "up", "pdf"),
                    "cac_number": "rc-1234567", "cac_doc": ref(u.id, "cac", "cert", "up", "pdf")}
            r = await env.call("POST", "/api/verification/submit", u, json={**body, "cac_number": "ABC"})
            assert r.status_code == 422 and "registration number" in r.text
            r = await env.call("POST", "/api/verification/submit", u, json=body)
            assert r.status_code == 200, r.text
            u = await env.db.get(User, body["nin_front"].split(":", 1)[1].split("/", 1)[0])
            await env.reload(u)
            assert u.cac_number == "RC-1234567" and u.business_registered is True
    run(go())


def test_driver_submission_and_encrypted_bvn():
    async def go():
        async with Env() as env:
            d = env.driver
            body = {"legal_first_name": "Tunde", "legal_last_name": "Bakare", "nin_number": "12345678901",
                    "nin_front": ref(d.id, "nin", "n"), "selfie": ref(d.id, "selfies", "s"),
                    "licence_number": "lag-12345-aa", "licence_doc": ref(d.id, "licences", "l"),
                    "bvn": "22233344455"}
            r = await env.call("POST", "/api/verification/submit", d, json=body)
            assert r.status_code == 200, r.text
            await env.reload(d)
            assert d.kyc_profile == "driver" and d.licence_number == "LAG-12345-AA" and d.bvn == "22233344455"
            raw = (await env.db.execute(text("SELECT bvn FROM users WHERE id = :id"), {"id": d.id})).scalar_one()
            assert raw != "22233344455"            # Fernet ciphertext at rest
            status = (await env.call("GET", "/api/verification/status", d)).json()
            assert status["documents"]["bvn"]["masked"] != "22233344455"
    run(go())


async def _submit_business(env):
    u = env.biz
    r = await env.call("POST", "/api/verification/submit", u, json={
        "registered": False, "owner_name": "Ada Obi", "nin_number": "12345678901",
        "nin_front": ref(u.id, "nin", "f"), "nin_back": ref(u.id, "nin", "b"), "selfie": ref(u.id, "selfies", "s")})
    assert r.status_code == 200, r.text


def test_admin_review_requires_checklist_and_is_logged():
    async def go():
        async with Env() as env:
            await _submit_business(env)
            q = (await env.call("GET", "/api/admin/verifications", env.admin)).json()
            item = next(v for v in q["verifications"] if v["id"] == env.biz.id)
            keys = [c["key"] for c in item["checklist"]]
            assert keys == ["docs_legible", "nin_number_matches", "name_matches_nin", "face_matches_id", "captured_live"]
            assert all(f["url"] for f in item["fields"] if "url" in f)            # signed URLs
            assert {f["capture"] for f in item["fields"] if f.get("capture")} == {"camera"}
            # non-admins can't see the queue
            assert (await env.call("GET", "/api/admin/verifications", env.biz)).status_code == 403

            url = f"/api/admin/verifications/{env.biz.id}/review"
            r = await env.call("POST", url, env.admin, json={"action": "approve"})
            assert r.status_code == 422 and r.json()["detail"]["code"] == "checklist_incomplete"
            r = await env.call("POST", url, env.admin, json={"action": "approve", "checklist": {k: True for k in keys[:-1]}})
            assert r.status_code == 422 and r.json()["detail"]["unticked"] == ["captured_live"]
            r = await env.call("POST", url, env.admin, json={"action": "approve", "checklist": {k: True for k in keys}})
            assert r.status_code == 200 and r.json()["status"] == "verified"
            await env.reload(env.biz)
            assert env.biz.kyc_checklist["_by"] == env.admin.id

            actions = [e.action for e in (await env.db.execute(select(AdminAuditLog))).scalars().all()]
            assert "kyc.view_queue" in actions and "kyc.approve" in actions
            log = (await env.call("GET", "/api/admin/audit-log", env.admin, params={"action": "kyc."})).json()
            assert log["total"] >= 2
    run(go())


def test_request_changes_lets_user_resubmit_and_admins_cannot_self_review():
    async def go():
        async with Env() as env:
            # an admin's own submission
            a = env.admin
            await env.call("POST", "/api/verification/submit", a, json={
                "registered": False, "owner_name": "Ops Person", "nin_number": "12345678901",
                "nin_front": ref(a.id, "nin", "f"), "nin_back": ref(a.id, "nin", "b"), "selfie": ref(a.id, "selfies", "s")})
            r = await env.call("POST", f"/api/admin/verifications/{a.id}/review", a, json={"action": "reject", "reject_reason": "x"})
            assert r.status_code == 403

            await _submit_business(env)
            url = f"/api/admin/verifications/{env.biz.id}/review"
            assert (await env.call("POST", url, env.admin, json={"action": "request_changes"})).status_code == 400
            r = await env.call("POST", url, env.admin, json={"action": "request_changes", "reject_reason": "NIN back is blurry"})
            assert r.json()["status"] == "changes_requested"
            st = (await env.call("GET", "/api/verification/status", env.biz)).json()
            assert st["can_submit"] and st["reject_reason"] == "NIN back is blurry"
            r = await env.call("POST", "/api/verification/submit", env.biz,
                               json={"registered": False, "nin_back": ref(env.biz.id, "nin", "b2")})
            assert r.status_code == 200
            # suspend
            r = await env.call("POST", url, env.admin, json={"action": "suspend", "reject_reason": "Fraud report"})
            assert r.json()["status"] == "suspended"
            assert (await env.call("POST", "/api/verification/submit", env.biz, json={})).status_code == 403
    run(go())


# ── super admin & admin team ──────────────────────────────────────────────────

def test_only_super_admin_manages_admins():
    async def go():
        async with Env() as env:
            assert (await env.call("GET", "/api/admin/admins", env.admin)).status_code == 403
            me = (await env.call("GET", "/api/admin/me", env.super)).json()
            assert me["is_super_admin"] and me["permissions"]["manage_admins"]
            admins = (await env.call("GET", "/api/admin/admins", env.super)).json()["admins"]
            assert {a["email"] for a in admins} == {"owner@strapq.ng", "ops@strapq.ng"}

            assert (await env.call("POST", "/api/admin/admins", env.admin, json={"email": env.driver.email})).status_code == 403
            assert (await env.call("POST", "/api/admin/admins", env.super, json={"email": "nobody@x.ng"})).status_code == 404
            r = await env.call("POST", "/api/admin/admins", env.super, json={"email": env.driver.email.upper()})
            assert r.status_code == 200
            await env.reload(env.driver)
            assert "admin" in env.driver.roles
            assert (await env.call("POST", "/api/admin/admins", env.super, json={"email": env.driver.email})).status_code == 409

            assert (await env.call("DELETE", f"/api/admin/admins/{env.super.id}", env.super)).status_code == 400
            assert (await env.call("DELETE", f"/api/admin/admins/{env.driver.id}", env.super)).status_code == 200
            await env.reload(env.driver)
            assert "admin" not in env.driver.roles
            actions = [e.action for e in (await env.db.execute(select(AdminAuditLog))).scalars().all()]
            assert actions.count("admin.add") == 1 and actions.count("admin.remove") == 1
    run(go())


# ── issue desk ────────────────────────────────────────────────────────────────

def test_issue_desk_flow():
    async def go():
        async with Env() as env:
            r = await env.call("POST", "/api/support/issues", env.biz, json={
                "category": "delivery", "subject": "Rider never came", "description": "Waited two hours at the shop."})
            assert r.status_code == 200, r.text
            issue = r.json()
            assert issue["reference"].startswith("ISS-") and issue["status"] == "open"
            # another user's order can't be attached
            o = Order(id=str(uuid.uuid4()), tracking_code="SQ-X1", merchant_id=env.stranger.id, order_type="delivery", status="pending")
            env.db.add(o)
            await env.db.commit()
            r = await env.call("POST", "/api/support/issues", env.biz, json={
                "category": "delivery", "subject": "Wrong", "description": "Not my order at all", "order_id": o.id})
            assert r.status_code == 404
            # users can't use the admin desk
            assert (await env.call("GET", "/api/admin/issues", env.biz)).status_code == 403

            lst = (await env.call("GET", "/api/admin/issues", env.admin, params={"status": "active"})).json()
            assert [i["id"] for i in lst["issues"]] == [issue["id"]] and lst["counts"]["open"] == 1

            iid = issue["id"]
            await env.call("POST", f"/api/admin/issues/{iid}/messages", env.admin, json={"body": "Rider flagged", "internal": True})
            d = (await env.call("POST", f"/api/admin/issues/{iid}/messages", env.admin, json={"body": "Sorry! Re-dispatching now."})).json()
            assert d["status"] == "in_progress" and d["assigned_to"]["id"] == env.admin.id
            mine = (await env.call("GET", f"/api/support/issues/{iid}", env.biz)).json()
            assert [m["body"] for m in mine["messages"]] == ["Sorry! Re-dispatching now."]   # no internal note

            r = await env.call("PATCH", f"/api/admin/issues/{iid}", env.admin, json={"status": "resolved"})
            assert r.status_code == 422
            r = await env.call("PATCH", f"/api/admin/issues/{iid}", env.admin,
                               json={"status": "resolved", "resolution": "New rider delivered; fee refunded."})
            assert r.json()["status"] == "resolved"
            # user replies → reopened; then closes
            r = await env.call("POST", f"/api/support/issues/{iid}/messages", env.biz, json={"body": "Still waiting for refund"})
            assert r.json()["status"] == "open"
            r = await env.call("POST", f"/api/support/issues/{iid}/close", env.biz)
            assert r.json()["status"] == "closed"
            assert (await env.call("POST", f"/api/support/issues/{iid}/messages", env.biz, json={"body": "x"})).status_code == 409
            actions = [e.action for e in (await env.db.execute(select(AdminAuditLog))).scalars().all()]
            assert {"issue.note", "issue.reply", "issue.update"} <= set(actions)
    run(go())


# ── live order view + chat ────────────────────────────────────────────────────

def test_live_order_view_and_chat():
    async def go():
        async with Env() as env:
            env.driver.vehicle_plate = "LAG-123-KK"
            o = Order(id=str(uuid.uuid4()), tracking_code="SQ-LIVE1", merchant_id=env.biz.id, order_type="delivery",
                      status="dispatched", delivery_fee=3000, payment_method="cash",
                      pickup_lat=6.45, pickup_lng=3.39, delivery_lat=6.60, delivery_lng=3.35)
            env.db.add(o)
            await env.db.commit()
            url = f"/api/orders/{o.id}"

            live = (await env.call("GET", f"{url}/live", env.biz)).json()
            assert live["my_role"] == "sender" and live["driver"] is None and not live["chat"]["enabled"]
            assert live["payment"]["method"] == "cash" and live["payment"]["delivery_fee"] == 3000
            assert live["payment"]["can_change"] is True
            r = await env.call("POST", f"{url}/chat", env.biz, json={"message": "hello?"})
            assert r.status_code == 409                                       # no driver yet
            assert (await env.call("GET", f"{url}/live", env.stranger)).status_code == 403

            o.assigned_driver_id, o.job_accepted_at, o.status = env.driver.id, datetime.now(timezone.utc), "matched"
            await env.db.commit()
            live = (await env.call("GET", f"{url}/live", env.biz)).json()
            assert live["driver"]["phone"] == env.driver.phone and live["driver"]["plate"] == "LAG-123-KK"
            assert live["chat"]["enabled"] and live["pickup"]["lat"] == 6.45
            dlive = (await env.call("GET", f"{url}/live", env.driver)).json()
            assert dlive["my_role"] == "driver" and dlive["sender"]["phone"] == env.biz.phone
            assert not dlive["payment"]["can_change"]

            r = await env.call("POST", f"{url}/chat", env.driver, json={"message": "I'm at the pickup"})
            assert r.status_code == 200 and r.json()["mine"] and r.json()["sender_role"] == "driver"
            assert (await env.call("GET", f"{url}/live", env.biz)).json()["chat"]["unread"] == 1
            msgs = (await env.call("GET", f"{url}/chat", env.biz)).json()["messages"]
            assert msgs[0]["message"] == "I'm at the pickup" and not msgs[0]["mine"] and msgs[0]["sender_name"] == "Ada"
            assert (await env.call("GET", f"{url}/live", env.biz)).json()["chat"]["unread"] == 0
            assert (await env.call("GET", f"{url}/chat", env.stranger)).status_code == 403
            assert (await env.call("POST", f"{url}/chat", env.biz, json={"message": "x" * 2001})).status_code == 422
    run(go())


def test_live_tracking_starts_at_acceptance_toward_pickup():
    """Sender sees the accepted driver approach the PICKUP (leg 1), then the drop-off (leg 2)."""
    async def go():
        async with Env() as env:
            env.driver.current_lat, env.driver.current_lng = 6.46, 3.39          # ~1.1 km from pickup
            env.driver.last_location_at = datetime.now(timezone.utc)
            o = Order(id=str(uuid.uuid4()), tracking_code="SQ-LEG01", merchant_id=env.biz.id, order_type="delivery",
                      status="matched", delivery_fee=3000, payment_method="cash",
                      assigned_driver_id=env.driver.id, job_accepted_at=datetime.now(timezone.utc),
                      pickup_lat=6.45, pickup_lng=3.39, delivery_lat=6.60, delivery_lng=3.35)
            env.db.add(o)
            await env.db.commit()
            url = f"/api/orders/{o.id}/live"

            live = (await env.call("GET", url, env.biz)).json()
            assert live["leg"] == "to_pickup"
            loc = live["location"]                      # falls back to the driver's last GPS fix
            assert loc and loc["lat"] == 6.46 and loc["leg"] == "to_pickup"
            assert 0.9 < loc["distance_km"] < 1.3       # measured to the pickup, not the drop-off

            o.pickup_verified, o.status = True, "in_transit"
            await env.db.commit()
            live = (await env.call("GET", url, env.biz)).json()
            assert live["leg"] == "to_dropoff" and live["location"]["distance_km"] > 10

            # stale GPS (> 30 min) is not shown as a live position
            env.driver.last_location_at = datetime.now(timezone.utc) - timedelta(hours=2)
            await env.db.commit()
            assert (await env.call("GET", url, env.biz)).json()["location"] is None
    run(go())


def test_kyc_partial_rejection_and_progress_tracker():
    """Admin can flag just 1 field to fix; approved fields stay accepted and user only fixes the flagged item."""
    async def go():
        async with Env() as env:
            # 1. Unregistered business submits all required live-camera KYC items
            f_front = ref(env.biz.id, "nin", "front")
            f_back = ref(env.biz.id, "nin", "back")
            f_selfie = ref(env.biz.id, "selfies", "selfie")
            r = await env.call("POST", "/api/verification/submit", env.biz, json={
                "registered": False, "owner_name": "Ada Okafor", "nin_number": "12345678901",
                "nin_front": f_front, "nin_back": f_back, "selfie": f_selfie,
            })
            assert r.status_code == 200 and r.json()["status"] == "under_review"

            # Progress tracker shows step 3 (Admin review) as current
            st = (await env.call("GET", "/api/verification/status", env.biz)).json()
            assert [s["state"] for s in st["steps"]] == ["done", "done", "current", "upcoming"]

            # 2. Admin flags ONLY nin_back as blurry (no need to reject the whole submission)
            r = await env.call("POST", f"/api/admin/verifications/{env.biz.id}/review", env.admin, json={
                "action": "request_changes",
                "flagged_fields": {"nin_back": "Blurry — retake in good light"},
            })
            assert r.status_code == 200 and r.json()["status"] == "changes_requested"

            req = (await env.call("GET", "/api/verification/requirements", env.biz)).json()
            assert req["flagged_fields"] == {"nin_back": "Blurry — retake in good light"}
            assert req["field_statuses"]["nin_back"]["status"] == "needs_fix"
            assert req["field_statuses"]["nin_front"]["status"] == "approved"
            assert req["field_statuses"]["selfie"]["status"] == "approved"
            assert req["steps"][1]["state"] == "action_needed"

            # 3. Resubmitting without updating the flagged item is rejected (422)
            r = await env.call("POST", "/api/verification/submit", env.biz, json={"registered": False})
            assert r.status_code == 422

            # 4. User retakes ONLY nin_back; previously approved items remain on file & accepted
            f_back2 = ref(env.biz.id, "nin", "back2")
            r = await env.call("POST", "/api/verification/submit", env.biz, json={
                "registered": False, "nin_back": f_back2,
            })
            assert r.status_code == 200 and r.json()["status"] == "under_review"
            detail = (await env.call("GET", f"/api/admin/verifications/{env.biz.id}", env.admin)).json()
            assert "nin_front" in detail["approved_fields"] and detail["flagged_fields"] == {}
    run(go())
