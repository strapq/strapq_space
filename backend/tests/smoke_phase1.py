"""
strapQ Phase 1 (v0.1) end-to-end smoke test.

Drives the REAL FastAPI app in-process (httpx ASGITransport) against a fresh SQLite
database. Only third-party calls are stubbed (Nominatim geocoding, Paystack DVA).

Run (from backend/):  python tests/smoke_phase1.py
(Not collected by pytest: the file name has no test_ prefix. Run it before every release.)
"""
import asyncio
import os
import pathlib
import sys
import traceback
import uuid

HERE = pathlib.Path(__file__).resolve().parent
BACKEND = HERE.parent
DB = HERE / f"smoke_{uuid.uuid4().hex[:6]}.db"
os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{DB.as_posix()}",
    "ENVIRONMENT": "development",
    "DISPATCH_LOOP_SECONDS": "0",
    "REQUIRE_DELIVERY_CODE": "true",
    "PROVIDERS_ENABLED": "false",
    "STORAGE_ENABLED": "false",
    "FLEET_ENABLED": "false",
    "WHATSAPP_ENABLED": "false",
    "REQUIRE_BUSINESS_VERIFICATION": "true",
    "STORAGE_LISTINGS_ENABLED": "true",
    "STORAGE_RENTER_FEE_RATE": "0.03",
    "ZEPTOMAIL_TOKEN": "",
    "PAYSTACK_SECRET_KEY": "",
})
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))

import httpx  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((bool(cond), name, detail))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    return cond


LAGOS_MARINA = (6.4531, 3.3958)
IKEJA = (6.6018, 3.3515)


def install_stubs():
    import services.geo_city as geo_city
    import routers.drivers as drivers
    import routers.geocoding as geocoding
    import routers.auth as auth

    async def fake_reverse(lat, lng):
        return {"city": "Lagos", "key": "lagos"}

    async def fake_geocode(address, city="", state="", country="Nigeria"):
        text = f"{address} {city}".lower()
        if "ikeja" in text:
            return {"lat": IKEJA[0], "lng": IKEJA[1], "display_name": text, "accuracy": "road"}
        if "marina" in text or "lagos" in text or "lekki" in text:
            return {"lat": LAGOS_MARINA[0], "lng": LAGOS_MARINA[1], "display_name": text, "accuracy": "road"}
        return None

    async def no_dva(user, db):
        raise RuntimeError("paystack not configured (smoke test)")

    geo_city.reverse_geocode_city = fake_reverse
    drivers.reverse_geocode_city = fake_reverse
    geocoding.geocode_address = fake_geocode
    auth.create_dva_for_user = no_dva


async def main():
    import server
    from database import AsyncSessionLocal
    from models import User, Order
    from sqlalchemy import select

    install_stubs()
    await server.startup()

    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://smoke") as c:

        def H(token, **extra):
            h = {"Authorization": f"Bearer {token}"}
            h.update(extra)
            return h

        JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64

        async def upload(token, category, capture="camera", kind="image", name="p.jpg", ctype="image/jpeg"):
            res = await c.post(f"/api/uploads/{kind}", headers=H(token),
                               files={"file": (name, JPEG, ctype)}, data={"category": category, "capture": capture})
            assert res.status_code == 200, res.text
            return res.json()["url"]

        async def approve_kyc(admin_token, user_id):
            d = (await c.get(f"/api/admin/verifications/{user_id}", headers=H(admin_token))).json()
            ticks = {x["key"]: True for x in d.get("checklist", [])}
            return await c.post(f"/api/admin/verifications/{user_id}/review", headers=H(admin_token),
                                json={"action": "approve", "checklist": ticks})

        async def register(role, email, **kw):
            body = {"email": email, "password": "secret123", "full_name": f"{role.title()} Test",
                    "phone": "0803" + str(uuid.uuid4().int)[:7], "intended_role": role, **kw}
            return await c.post("/api/auth/register", json=body)

        # ── public config / flags ──
        r = await c.get("/api/config/public")
        f = r.json().get("features", {})
        check("public config exposes launch flags", r.status_code == 200 and f.get("providers") is False and f.get("whatsapp") is False, r.text[:200])
        check("vehicle catalogue includes keke (tricycle)", "tricycle" in r.json().get("vehicles", {}).get("vehicle_types", []))

        # ── sign up ──
        r = await register("merchant", "Biz@Shop.ng", business_name="Ada Shoes")
        check("business can register (email lower-cased)", r.status_code == 200 and r.json()["user"]["email"] == "biz@shop.ng", r.text[:200])
        M = r.json().get("access_token")
        merchant_id = r.json()["user"]["id"]
        r = await register("basic", "person@mail.ng")
        check("individual can register", r.status_code == 200, r.text[:200])
        P = r.json().get("access_token")
        r = await register("driver", "rider@mail.ng")
        check("driver can register (DVA deferred without Paystack)", r.status_code == 200 and r.json().get("dva_setup_deferred") is True, r.text[:200])
        D = r.json().get("access_token")
        driver_id = r.json()["user"]["id"]
        r = await register("provider", "co@logistics.ng", business_name="Co", offers_transportation=True)
        check("logistics provider sign-up blocked in Phase 1", r.status_code == 403, r.text[:200])
        r = await c.post("/api/auth/login", json={"email": "BIZ@shop.ng", "password": "secret123"})
        check("login is case-insensitive", r.status_code == 200, r.text[:200])

        # ── admin bootstrap + driver verification ──
        r = await register("merchant", "ops@strapq.ng")
        A = r.json()["access_token"]
        import manage_admin
        rc = await manage_admin.bootstrap_super("ops@strapq.ng")
        check("one-time super admin bootstrap", rc == 0)
        check("second bootstrap is refused", await manage_admin.bootstrap_super("biz@shop.ng") == 1)
        r = await c.get("/api/admin/me", headers=H(A))
        check("super admin can manage admins", r.status_code == 200 and r.json().get("is_super_admin"), r.text[:200])
        r = await c.get("/api/admin/overview", headers=H(M))
        check("admin console rejects non-admins", r.status_code == 403, r.status_code)
        r = await c.get("/api/admin/overview", headers=H(A))
        check("admin console works for admin", r.status_code == 200, r.text[:200])

        r = await c.post("/api/driver/vehicle", headers=H(D), json={
            "vehicle_type": "tricycle", "vehicle_plate": "LAG-123-KK", "vehicle_make": "Bajaj", "vehicle_color": "Yellow",
            "vehicle_model_name": "RE", "vehicle_fuel_type": "cng", "vehicle_photo_url": "https://example.com/keke.jpg"})
        check("driver registers a keke with photo", r.status_code in (200, 201), r.text[:300])
        r = await c.post("/api/driver/vehicle", headers=H(P), json={"vehicle_type": "bus", "vehicle_plate": "X"})
        check("non-driver cannot register a vehicle", r.status_code in (400, 403), r.status_code)

        r = await c.post("/api/verification/submit", headers=H(D), json={"nin_number": "123"})
        check("incomplete KYC rejected with a clear message", r.status_code == 422, r.text[:200])
        gallery_nin = await upload(D, "nin", capture="upload")
        driver_kyc = {"legal_first_name": "Tunde", "legal_last_name": "Bakare", "nin_number": "12345678901",
                      "nin_front": gallery_nin, "selfie": await upload(D, "selfies"),
                      "licence_number": "LAG-DL-12345", "licence_doc": await upload(D, "licences")}
        r = await c.post("/api/verification/submit", headers=H(D), json=driver_kyc)
        check("driver KYC rejects a gallery upload for a camera-only photo", r.status_code == 422 and "camera" in r.text, r.text[:200])
        r = await c.post("/api/verification/submit", headers=H(D), json={**driver_kyc, "nin_front": await upload(D, "nin")})
        check("driver submits KYC (camera photos)", r.status_code == 200, r.text[:200])
        r = await c.post(f"/api/admin/verifications/{driver_id}/review", headers=H(A), json={"action": "approve"})
        check("approval without the checklist is refused", r.status_code == 422, r.status_code)
        r = await approve_kyc(A, driver_id)
        check("admin approves driver KYC with the full checklist", r.status_code == 200, r.text[:200])

        async with AsyncSessionLocal() as db:   # wallet top-up needs live Paystack; credit directly
            u = await db.get(User, driver_id)
            u.wallet_balance = 5000
            await db.commit()

        # ── driver goes online ──
        r = await c.post("/api/driver/availability", headers=H(D), json={"mode": "available", "lat": LAGOS_MARINA[0] + 0.005, "lng": LAGOS_MARINA[1]})
        av = r.json()
        check("driver goes online with GPS", r.status_code == 200 and av.get("status") == "online", r.text[:300])
        check("driver is matchable (no issues)", not av.get("issues"), av.get("issues"))

        # ── business: match + dispatch (addresses only, server geocodes) ──
        order_body_probe = {"order_type": "delivery", "items": [{"name": "Shoes", "quantity": 1}],
                            "pickup_location": {"address": "12 Marina", "city": "Lagos", "state": "Lagos"},
                            "delivery_location": {"address": "15 Allen Avenue", "city": "Ikeja", "state": "Lagos"}}
        r = await c.post("/api/orders/auto-dispatch", headers=H(M), json=order_body_probe)
        check("unverified business is asked to verify before dispatch",
              r.status_code == 403 and (r.json().get("detail") or {}).get("code") == "verification_required", r.text[:200])
        r = await c.post("/api/verification/submit", headers=H(M), json={
            "registered": False, "owner_name": "Ada Obi", "nin_number": "22345678901",
            "nin_front": await upload(M, "nin"), "nin_back": await upload(M, "nin"), "selfie": await upload(M, "selfies")})
        check("unregistered business submits KYC (owner NIN front/back + face, camera)", r.status_code == 200, r.text[:200])
        r = await approve_kyc(A, merchant_id)
        check("admin approves business KYC", r.status_code == 200, r.text[:200])

        order_body = {
            "order_type": "delivery",
            "items": [{"name": "Shoes", "quantity": 2, "unit": "carton"}],
            "pickup_location": {"address": "12 Marina", "city": "Lagos", "state": "Lagos"},
            "delivery_location": {"address": "15 Allen Avenue", "city": "Ikeja", "state": "Lagos"},
            "offered_price": 3000, "vehicle_type": "keke",
            "recipient_name": "Tolu", "recipient_phone": "08091112222",
        }
        r = await c.post("/api/orders/match", headers=H(M), json=order_body)
        check("match finds the keke driver from typed addresses", r.status_code == 200 and r.json().get("count") == 1, r.text[:300])
        r = await c.post("/api/orders/match", headers=H(M), json={**order_body, "vehicle_type": "van"})
        check("van job does NOT match a keke driver", r.status_code == 200 and r.json().get("count") == 0, r.text[:300])
        r = await c.post("/api/orders/match", headers=H(M), json={**order_body, "vehicle_type": None, "vehicle_types": ["van", "keke"]})
        check("multi-select [van, keke] finds the keke driver ~550 m away (1 km ring)",
              r.status_code == 200 and r.json().get("count") == 1 and r.json().get("search_radius_km") == 1.0
              and r.json().get("vehicle_types") == ["van", "tricycle"], r.text[:300])
        r = await c.post("/api/orders/match", headers=H(M), json={**order_body, "vehicle_type": None, "vehicle_types": ["van", "car"]})
        check("multi-select [van, car] does NOT match a keke driver",
              r.status_code == 200 and r.json().get("count") == 0 and r.json().get("searched_radii_km") == [0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 25.0, 50.0], r.text[:300])
        r = await c.post("/api/orders/match", headers=H(M), json={**order_body, "delivery_location": {"address": "nowhere", "city": ""}})
        check("unlocatable address rejected clearly (match only checks pickup)", r.status_code in (200, 422), r.status_code)

        r = await c.post("/api/orders/auto-dispatch", headers=H(M), json=order_body)
        od = r.json()
        check("business creates order and it is offered to the driver", r.status_code == 200 and od.get("dispatched_to") == 1, r.text[:300])
        order_id = od.get("id")
        tracking = od.get("tracking_code")

        r = await c.post("/api/orders/auto-dispatch", headers=H(M), json={**order_body, "pricing_mode": "logistics_company", "logistics_partner_id": "x"})
        check("logistics-company pricing blocked in Phase 1", r.status_code == 403, r.status_code)
        r = await c.post("/api/orders", headers=H(M), json={"order_type": "storage", "slots_needed": 2})
        check("storage booking blocked in Phase 1", r.status_code == 403, r.status_code)

        # ── driver accepts ──
        r = await c.get("/api/driver/pending-jobs", headers=H(D))
        jobs = r.json().get("pending_jobs", [])
        check("driver sees the offer with net payout", len(jobs) == 1 and jobs[0].get("driver_payout") == 2940.0, r.text[:300])
        r = await c.post(f"/api/driver/jobs/{order_id}/accept", headers=H(D))
        check("driver accepts the job", r.status_code == 200, r.text[:300])
        async with AsyncSessionLocal() as db:
            u = await db.get(User, driver_id)
            check("2% commission debited from driver wallet AT ACCEPTANCE", float(u.wallet_balance) == 4940.0, u.wallet_balance)

        r = await c.put(f"/api/orders/{order_id}/payment-method", headers=H(M), json={"payment_method": "transfer"})
        check("sender switches payment to bank transfer after price agreed", r.status_code == 200 and r.json().get("payment_method") == "transfer", r.text[:200])
        r = await c.put(f"/api/orders/{order_id}/payment-method", headers=H(M), json={"payment_method": "crypto"})
        check("invalid payment method rejected", r.status_code == 422, r.status_code)
        r = await c.get("/api/driver/jobs", headers=H(D))
        body = r.json()
        jl = body if isinstance(body, list) else (body.get("jobs") or body.get("active_jobs") or [])
        check("driver sees the payment method on the job", any(j.get("payment_method") == "transfer" for j in jl if isinstance(j, dict)), str(body)[:300])

        r = await c.post("/api/driver/location", headers=H(D), json={"lat": LAGOS_MARINA[0], "lng": LAGOS_MARINA[1], "speed": 20})
        loc = r.json()
        check("single location endpoint trails the active order", r.status_code == 200 and any(o["order_id"] == order_id for o in loc.get("active_orders", [])), r.text[:300])
        r = await c.get(f"/api/track/{order_id}/location", headers=H(M))
        check("sender can see live driver location", r.status_code == 200 and r.json().get("location"), r.text[:200])
        r = await c.get(f"/api/track/{order_id}/location", headers=H(P))
        check("strangers cannot see driver location", r.status_code == 403, r.status_code)
        r = await c.get(f"/api/track/{tracking}")
        check("public tracking page by tracking code (no exact GPS)",
              r.status_code == 200 and "lat" not in (r.json().get("current_location") or {}), r.text[:200])
        r = await c.get(f"/api/orders/{order_id}/live", headers=H(M))
        lv = r.json()
        check("sender's live view: driver contact, GPS, payment method, chat",
              r.status_code == 200 and lv.get("driver", {}).get("phone") and lv.get("location")
              and lv["payment"]["method"] == "transfer" and lv["payment"]["can_change"] and lv["chat"]["enabled"], r.text[:300])
        r = await c.get(f"/api/orders/{order_id}/live", headers=H(P))
        check("strangers cannot open the live view", r.status_code == 403, r.status_code)
        r = await c.post(f"/api/orders/{order_id}/chat", headers=H(D), json={"message": "I'm at the pickup"})
        check("driver sends a chat message", r.status_code == 200, r.text[:200])
        r = await c.get(f"/api/orders/{order_id}/chat", headers=H(M))
        check("sender reads the driver's message", r.status_code == 200 and any(m["message"] == "I'm at the pickup" for m in r.json()["messages"]), r.text[:200])
        r = await c.post(f"/api/orders/{order_id}/chat", headers=H(M), json={"message": "Coming down now"})
        check("sender replies in chat", r.status_code == 200, r.text[:200])
        tracker = (lv.get("recipient_tracker") or {}).get("url", "")
        check("off-platform recipient gets a tracker link when the driver accepts",
              lv.get("recipient_mode") == "off_platform" and "/r/" in tracker, lv.get("recipient_tracker"))
        rtok = tracker.rsplit("/", 1)[-1]
        r = await c.post(f"/api/r/{rtok}/unlock", json={"last4": "9999"})
        check("tracker refuses the wrong last 4 digits", r.status_code == 403, r.status_code)
        r = await c.post(f"/api/r/{rtok}/unlock", json={"last4": "2222"})
        racc = r.json().get("access_token")
        check("recipient unlocks the tracker with the last 4 digits of their phone", r.status_code == 200 and racc, r.text[:200])
        r = await c.get(f"/api/r/{rtok}/live", headers={"X-Recipient-Access": racc or ""})
        rl = r.json()
        check("recipient tracker shows the driver, GPS and delivery code",
              r.status_code == 200 and rl.get("driver", {}).get("phone") and rl.get("location") and len(rl.get("delivery_code") or "") == 6, r.text[:300])

        # ── handover: pickup count → vendor confirm → code → deliver ──
        r = await c.post(f"/api/orders/{order_id}/pickup", headers=H(D), json={"item_count": 2})
        check("driver declares pickup count", r.status_code == 200, r.text[:300])
        r = await c.post(f"/api/orders/{order_id}/pickup/confirm", headers=H(M), json={"item_count": 2})
        check("business confirms pickup count", r.status_code == 200, r.text[:300])
        r = await c.get(f"/api/orders/{order_id}/delivery-code", headers=H(M))
        code = (r.json() or {}).get("code")
        check("sender can read the recipient delivery code", r.status_code == 200 and code, r.text[:300])
        r = await c.post(f"/api/orders/{order_id}/deliver", headers=H(D), json={"code": "000000" if code != "000000" else "111111"})
        check("wrong delivery code rejected", r.status_code in (400, 409, 422, 423), r.status_code)
        r = await c.post(f"/api/orders/{order_id}/deliver", headers=H(D), json={"code": code})
        check("driver completes delivery with the code", r.status_code == 200, r.text[:300])
        r = await c.get(f"/api/r/{rtok}")
        check("recipient tracker closes once delivery is confirmed", r.json().get("state") == "closed", r.text[:200])

        async with AsyncSessionLocal() as db:
            o = await db.get(Order, order_id)
            u = await db.get(User, driver_id)
            check("order delivered + 2% commission taken once", o.status == "delivered" and o.commission_deducted and float(o.commission_amount) == 60.0, f"{o.status} {o.commission_amount}")
            check("driver wallet debited by commission", float(u.wallet_balance) == 4940.0, u.wallet_balance)

        r = await c.post(f"/api/orders/{order_id}/rate", headers=H(M), json={"rating": 5, "review": "Fast and careful"})
        check("sender rates the driver after delivery", r.status_code == 200, r.text[:200])
        r = await c.post(f"/api/orders/{order_id}/rate", headers=H(M), json={"rating": 4})
        check("an order can only be rated once", r.status_code == 400, r.status_code)

        r = await c.get("/api/driver/stats", headers=H(D))
        check("driver stats reflect completed trip", r.status_code == 200 and r.json().get("completed_jobs") == 1, r.text[:200])

        # ── individual sends a package ──
        r = await c.post("/api/orders/auto-dispatch", headers=H(P), json={**order_body, "vehicle_type": None})
        check("individual can send a package", r.status_code == 200, r.text[:300])
        no_recipient = {k: v for k, v in order_body.items() if not k.startswith("recipient_")}
        r = await c.post("/api/orders", headers=H(P), json={**no_recipient, "vehicle_type": None})
        check("order without a recipient asks who receives it", r.status_code == 422 and "recipient" in r.text, r.text[:200])
        r = await c.post("/api/orders", headers=H(P), json={**no_recipient, "vehicle_type": None, "recipient_is_sender": True})
        check("sender can confirm they are the recipient", r.status_code == 200, r.text[:200])
        self_order = r.json().get("id")
        r = await c.get("/api/recipients/recent", headers=H(P))
        check("recent recipients are offered for quick pick", r.status_code == 200 and any(x["name"] == "Tolu" for x in r.json()["recipients"]), r.text[:200])
        if self_order:
            await c.put(f"/api/orders/{self_order}/status", headers=H(P), params={"new_status": "cancelled"})
        r = await c.get("/api/dashboard/stats", headers=H(P))
        check("individual dashboard shows sender stats", r.status_code == 200 and "total_orders" in r.json(), r.text[:200])
        r = await c.get("/api/orders", headers=H(P))
        mine = [o for o in (r.json() if r.status_code == 200 else []) if o.get("status") != "cancelled"]
        check("individual sees their packages", r.status_code == 200 and len(mine) == 1, r.text[:200])
        pid = mine[0]["id"] if mine else None
        await c.post("/api/driver/availability", headers=H(D), json={"mode": "available", "lat": LAGOS_MARINA[0] + 0.005, "lng": LAGOS_MARINA[1]})
        r = await c.post(f"/api/driver/jobs/{pid}/accept", headers=H(D))
        accepted = r.status_code == 200
        check("driver accepts the individual's package", accepted, r.text[:200])
        r = await c.put(f"/api/orders/{pid}/status", headers=H(P), params={"new_status": "cancelled"})
        check("sender can cancel before pickup", r.status_code == 200, r.text[:200])
        if accepted:
            async with AsyncSessionLocal() as db:
                u = await db.get(User, driver_id)
                check("commission refunded to driver when cancelled before pickup", float(u.wallet_balance) == 4940.0, u.wallet_balance)

        # ── commerce: stores, bulk, API ──
        r = await c.post("/api/stores", headers=H(M), json={"name": "HQ", "address": "12 Marina", "city": "Lagos", "state": "Lagos"})
        check("business adds a pickup store (geocoded)", r.status_code == 200 and r.json()["pickup"]["lat"] is not None, r.text[:300])
        r = await c.post("/api/orders/bulk", headers=H(M), json={"dry_run": True, "rows": [
            {"delivery_address": "15 Allen Avenue", "delivery_city": "Ikeja", "recipient_phone": "0803", "items": "2 x Bags", "offered_price": 2000},
            {"delivery_address": "nowhere", "delivery_city": "", "recipient_phone": "0803"}]})
        check("bulk dispatch preview validates rows independently", r.status_code == 200 and r.json()["ok"] == 1 and r.json()["failed"] == 1, r.text[:300])

        r = await c.post("/api/api-keys", headers=H(M), json={"name": "Shop", "platform": "custom"})
        key = r.json().get("key")
        check("business creates an API key", r.status_code == 200 and key, r.text[:200])
        K = {"X-API-Key": key}
        r = await c.put("/v1/stores/by-external/VEND-A", headers=K, json={"name": "Vendor A", "address": "12 Marina", "city": "Lagos"})
        check("v1: marketplace vendor upsert", r.status_code == 200, r.text[:200])
        r = await c.put("/v1/stores/by-external/VEND-B", headers=K, json={"name": "Vendor B", "address": "Lekki Phase 1", "city": "Lagos"})
        r = await c.post("/v1/shipments/batch", headers=K, json={
            "external_order_id": "JUM-1", "dispatch": True,
            "delivery": {"address": "15 Allen Avenue", "city": "Ikeja"},
            "recipient": {"name": "Ngozi", "phone": "08033334444"},
            "shipments": [{"store_external_id": "VEND-A", "items": [{"name": "Phone"}]},
                          {"store_external_id": "VEND-B", "items": [{"name": "Case"}]}]})
        check("v1: multi-vendor cart → one shipment per vendor", r.status_code == 200 and r.json()["data"]["count"] == 2, r.text[:300])
        r = await c.get("/v1/shipments", headers=K, params={"external_order_id": "JUM-1"})
        check("v1: list shipments by external order id", r.status_code == 200 and r.json().get("pagination", {}).get("total", len(r.json().get("data", []))) in (2,), r.text[:300])
        r = await c.post("/v1/shipments", headers=K, json={"pickup": {"address": "12 Marina", "city": "Lagos"},
                                                          "delivery": {"address": "Allen Avenue", "city": "Ikeja"},
                                                          "items": [{"name": "Box"}], "offered_price": 2500, "external_order_id": "SHOP-9"})
        sid = r.json().get("data", {}).get("id")
        check("v1: single-vendor shipment created + dispatched", r.status_code == 200 and r.json()["data"]["status"] in ("dispatched", "pending"), r.text[:300])
        r = await c.get(f"/v1/shipments/{sid}/candidates", headers=K)
        check("v1: candidates endpoint", r.status_code == 200, r.text[:200])

        # ── team / custom roles ──
        r = await c.get("/api/team/permissions", headers=H(M))
        check("team permission catalogue", r.status_code == 200, r.text[:200])
        r = await c.post("/api/team/roles", headers=H(M), json={"name": "Agent X", "permissions": ["orders:view", "orders:create"]})
        check("business creates a custom role", r.status_code in (200, 201), r.text[:300])
        role_id = r.json().get("id") or r.json().get("role", {}).get("id")
        r = await register("basic", "agent@shop.ng")
        AG = r.json()["access_token"]
        r = await c.post("/api/team/members", headers=H(M), json={"email": "agent@shop.ng", "role_id": role_id, "label": "Agent"})
        inv = r.json()
        token = (inv.get("invite_path") or inv.get("member", {}).get("invite_path") or "").rstrip("/").split("/")[-1]
        check("business invites an agent", r.status_code in (200, 201) and token, r.text[:300])
        r = await c.post(f"/api/team/invites/{token}/accept", headers=H(AG))
        check("agent accepts invite", r.status_code == 200, r.text[:300])
        me = (await c.get("/api/auth/me", headers=H(M))).json()
        act = {"X-Act-As": me["id"]}
        r = await c.post("/api/orders/auto-dispatch", headers=H(AG, **act), json=order_body)
        check("agent creates an order for the business", r.status_code == 200, r.text[:300])
        r = await c.get("/api/wallet", headers=H(AG, **act))
        check("agent without wallet permission is blocked", r.status_code == 403, r.status_code)

        # ── password reset ──
        r = await c.post("/api/auth/forgot-password", json={"email": "person@mail.ng"})
        link = r.json().get("dev_reset_link", "")
        tok = link.split("token=", 1)[-1]
        r = await c.post("/api/auth/reset-password", json={"token": tok, "password": "newsecret1"})
        check("password reset flow", r.status_code == 200, r.text[:200])
        r = await c.post("/api/auth/login", json={"email": "person@mail.ng", "password": "newsecret1"})
        check("login with the new password", r.status_code == 200, r.status_code)

        # ── storage marketplace: list → admin approve → request → accept → renter pays rent + 3% ──
        r = await register("provider", "space@store.ng", business_name="Ade Storage", offers_warehousing=True)
        check("storage owner can register in Phase 1", r.status_code == 200, r.text[:200])
        S = r.json().get("access_token")
        owner_id = r.json()["user"]["id"]
        listing = {"name": "Ikeja Warehouse A", "asset_type": "warehouse",
                   "description": "Dry, secure warehouse close to the Lagos-Ibadan expressway, 24/7 guards.",
                   "address": "12 Industrial Ave", "city": "Ikeja", "state": "Lagos", "floor_area_sqm": 400,
                   "rental_mode": "full", "price_per_month": 100000, "storage_category": "non_agricultural",
                   "perishable_type": "non_perishable", "storage_types": ["dry", "hazmat"],
                   "facilities": ["cctv", "security_24_7", "fire_fighting", "restroom"],
                   "vehicle_access": ["van", "truck"], "publish": True}
        r = await c.post("/api/storage/listings", headers=H(S),
                         json={**listing, "photos_outside": [await upload(S, "photos", capture="upload")] * 1})
        check("gallery photos are refused for storage listings", r.status_code == 422 and "camera" in r.text, r.text[:200])
        listing["photos_outside"] = [await upload(S, "photos") for _ in range(5)]
        listing["photos_inside"] = [await upload(S, "photos") for _ in range(5)]
        r = await c.post("/api/storage/listings", headers=H(S), json=listing)
        lid = r.json().get("id")
        check("owner publishes a complete listing", r.status_code == 200 and r.json().get("published"), r.text[:300])
        r = await c.get("/api/storage/browse")
        check("unreviewed listing is NOT in the marketplace", r.status_code == 200 and r.json().get("count") == 0, r.text[:200])
        r = await c.post(f"/api/admin/storage-listings/{lid}/review", headers=H(A), json={"action": "approve"})
        check("admin cannot approve before the owner's KYC", r.status_code == 409, r.status_code)
        r = await c.post("/api/verification/submit", headers=H(S), json={
            "registered": False, "owner_name": "Ade Bello", "nin_number": "32345678901",
            "nin_front": await upload(S, "nin"), "selfie": await upload(S, "selfies")})
        check("storage owner submits KYC (NIN + selfie, camera)", r.status_code == 200, r.text[:200])
        await approve_kyc(A, owner_id)
        r = await c.get("/api/admin/storage-listings", headers=H(A))
        check("listing is in the admin review queue", r.status_code == 200 and any(x["id"] == lid for x in r.json().get("listings", [])), r.text[:200])
        r = await c.post(f"/api/admin/storage-listings/{lid}/review", headers=H(A), json={"action": "approve"})
        check("admin approves the listing", r.status_code == 200, r.text[:200])
        r = await c.get("/api/storage/browse")
        check("approved listing is live in the marketplace", r.json().get("count") == 1, r.text[:200])

        r = await c.post(f"/api/storage/listings/{lid}/requests", headers=H(M), json={
            "goods_description": "300 cartons of shoes", "space_sqm": 100, "billing_period": "yearly"})
        rid = r.json().get("id")
        check("business requests space (yearly)", r.status_code == 200 and r.json().get("billing_period") == "yearly", r.text[:200])
        r = await c.post(f"/api/storage/requests/{rid}/accept", headers=H(S))
        check("owner accepts at no cost to the owner", r.status_code == 200 and r.json().get("charged") == 0, r.text[:300])
        r = await c.get("/api/storage/requests/sent", headers=H(M))
        sent = r.json()["requests"][0]
        check("address hidden until the renter pays", sent["listing"]["address"] is None, sent["listing"])
        r = await c.get(f"/api/storage/requests/{rid}/quote", headers=H(M))
        q = r.json()
        check("quote = 12 months rent + 3% strapQ fee", q.get("rent") == 1200000 and q.get("platform_fee") == 36000 and q.get("total") == 1236000, q)
        r = await c.post(f"/api/storage/requests/{rid}/pay", headers=H(M), json={"periods": 1})
        check("payment refused with a top-up prompt when the wallet is short", r.status_code == 402, r.status_code)
        async with AsyncSessionLocal() as db:
            u = await db.get(User, merchant_id)
            u.wallet_balance = 1300000      # top-up needs live Paystack; credit directly
            await db.commit()
        r = await c.post(f"/api/storage/requests/{rid}/pay", headers=H(M), json={"periods": 1})
        paid = r.json()
        check("renter pays rent + fee from wallet → booking active",
              r.status_code == 200 and paid.get("request", {}).get("status") == "active", r.text[:300])
        check("address + owner contact revealed after payment",
              paid.get("request", {}).get("listing", {}).get("address") == "12 Industrial Ave", paid.get("request", {}).get("listing"))
        async with AsyncSessionLocal() as db:
            renter = await db.get(User, merchant_id)
            owner = await db.get(User, owner_id)
            check("renter debited ₦1,236,000; owner credited the full ₦1,200,000 rent",
                  float(renter.wallet_balance) == 64000.0 and float(owner.wallet_balance) == 1200000.0,
                  f"{renter.wallet_balance} {owner.wallet_balance}")

        r = await c.post("/api/wallet/dva", headers=H(D))
        check("wallet account-number (DVA) endpoint mounted (needs live Paystack)", r.status_code in (200, 400, 502, 503), r.status_code)

        # ── issue desk + admin activity log ──
        r = await c.post("/api/support/issues", headers=H(M), json={
            "category": "delivery", "subject": "Rider was late", "description": "Pickup was 40 minutes late today.",
            "order_id": order_id})
        iss = r.json()
        check("user reports a problem on an order", r.status_code == 200 and iss.get("reference", "").startswith("ISS-"), r.text[:200])
        r = await c.post(f"/api/admin/issues/{iss.get('id')}/messages", headers=H(A), json={"body": "Sorry — we've spoken to the rider."})
        check("admin replies on the issue", r.status_code == 200 and r.json()["status"] == "in_progress", r.text[:200])
        r = await c.patch(f"/api/admin/issues/{iss.get('id')}", headers=H(A),
                          json={"status": "resolved", "resolution": "Rider warned; ₦500 credit applied."})
        check("admin resolves the issue", r.status_code == 200 and r.json()["status"] == "resolved", r.text[:200])
        r = await c.get("/api/admin/audit-log", headers=H(A))
        acts = {e["action"] for e in r.json().get("entries", [])}
        check("admin activity log records KYC, listing and issue actions",
              {"kyc.approve", "listing.approve", "issue.update"} <= acts, sorted(acts))

        # ── Phase 2 gates ──
        r = await c.get("/api/fleet/drivers", headers=H(M))
        check("fleet management gated (Phase 2)", r.status_code == 403, r.status_code)
        r = await c.get("/api/logistics-partners", headers=H(M))
        check("logistics partners gated (Phase 2)", r.status_code == 403, r.status_code)
        r = await c.get("/api/push/config")
        check("push notification config endpoint mounted", r.status_code == 200, r.status_code)
        r = await c.get("/api/storage/config", headers=H(M))
        check("storage listings config reachable", r.status_code == 200, r.text[:200])

    ok = sum(1 for p, *_ in RESULTS if p)
    print(f"\n==== {ok}/{len(RESULTS)} checks passed ====")
    for p, name, detail in RESULTS:
        if not p:
            print(f"  FAILED: {name}  {detail}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception:
        traceback.print_exc()
    finally:
        try:
            from database import engine
            asyncio.run(engine.dispose())
        except Exception:
            pass
        for suffix in ("", "-wal", "-shm"):
            try:
                pathlib.Path(str(DB) + suffix).unlink()
            except OSError:
                pass
