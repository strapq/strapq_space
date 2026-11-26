# /app/backend/services/fms.py
# Fleet Management System (FMS) integration — lets a logistics company that runs its
# own dispatch software (Onfleet, Tookan, in-house…) work strapQ jobs without a second app.
#
#   dispatch_mode (per LogisticsPartner):
#     strapq_app  jobs are offered to the company's drivers in the strapQ driver app (default)
#     own_system  no in-app offers; a signed `job.offered` webhook goes to the company's FMS,
#                 which assigns one of its drivers via POST /v1/dispatch/jobs/{id}/assign
#     hybrid      both at once — whoever claims first wins (same race-safe claim_order path)
#
#   Drivers are synced by the company's own ID (users.external_id, unique per company).
#   fms_only drivers have no strapQ login; they never get in-app offers, and — like every
#   managed driver — their commission and earnings go through the company wallet.

import logging
import secrets
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Order, OrderOffer, LogisticsPartner

logger = logging.getLogger("strapq")

DISPATCH_MODES = ("strapq_app", "own_system", "hybrid")
JOB_EVENTS = ("job.offered", "job.assigned", "job.cancelled", "job.completed")
FMS_SCOPES = ["fleet:read", "fleet:write", "dispatch:read", "dispatch:write", "webhooks:manage"]
DRIVER_STATUSES = ("online", "busy", "away", "offline")
CLOSED = ("delivered", "completed", "cancelled")


def mode_of(partner: LogisticsPartner | None) -> str:
    m = (getattr(partner, "dispatch_mode", None) or "strapq_app") if partner else "strapq_app"
    return m if m in DISPATCH_MODES else "strapq_app"


def sends_to_fms(partner: LogisticsPartner | None) -> bool:
    return bool(partner) and mode_of(partner) in ("own_system", "hybrid")


def offers_in_app(partner: LogisticsPartner | None) -> bool:
    return mode_of(partner) != "own_system"


def phone_key(phone: str | None) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else ""


async def company_partners(db: AsyncSession, user_id: str) -> list[LogisticsPartner]:
    return list((await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.user_id == user_id)
    )).scalars().all())


def _place(addr, city, state, lat, lng) -> dict:
    return {"address": addr, "city": city, "state": state, "lat": lat, "lng": lng}


def job_payload(order: Order, partner: LogisticsPartner | None = None, driver: User | None = None) -> dict:
    """What an FMS sees about a job. No delivery codes, no merchant wallet data."""
    out = {
        "job_id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "partner_id": order.assigned_partner_id,
        "partner_name": partner.business_name if partner else None,
        "pickup": _place(order.pickup_address, order.pickup_city, order.pickup_state, order.pickup_lat, order.pickup_lng),
        "dropoff": _place(order.delivery_address, order.delivery_city, order.delivery_state,
                          order.delivery_lat, order.delivery_lng),
        "delivery_fee": float(order.delivery_fee or order.total_price or 0),
        "is_instant": bool(order.is_instant if order.is_instant is not None else True),
        "vehicle_size": order.vehicle_size,
        "items": order.items or [],
        "notes": order.notes,
        "recipient_name": order.off_platform_recipient_name,
        "pickup_verified": bool(order.pickup_verified),
        "offered_at": order.job_offered_at.isoformat() if order.job_offered_at else None,
        "accepted_at": order.job_accepted_at.isoformat() if order.job_accepted_at else None,
        "driver": None,
    }
    if order.assigned_driver_id:
        out["driver"] = {
            "id": order.assigned_driver_id,
            "external_id": driver.external_id if driver else None,
            "name": driver.full_name if driver else None,
        }
    return out


async def fire_job_event(db: AsyncSession, order: Order, event: str,
                         partner: LogisticsPartner | None = None, extra: dict | None = None) -> int:
    """Send a job.* webhook to the carrier's FMS when it runs own_system / hybrid. Never raises."""
    try:
        if partner is None and order.assigned_partner_id:
            partner = await db.get(LogisticsPartner, order.assigned_partner_id)
        if not sends_to_fms(partner):
            return 0
        from services.v1.webhook_dispatcher import dispatch_event
        driver = await db.get(User, order.assigned_driver_id) if order.assigned_driver_id else None
        data = job_payload(order, partner, driver)
        if extra:
            data.update(extra)
        return await dispatch_event(db, user_id=partner.user_id, event=event, data=data)
    except Exception as exc:  # noqa: BLE001 — webhooks must never break dispatch
        logger.warning(f"FMS webhook {event} failed for order {getattr(order, 'id', '?')}: {exc}")
        try:
            await db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return 0


# ── Drivers ─────────────────────────────────────────────────────────────────

async def find_company_driver(db: AsyncSession, company_id: str, external_id: str) -> User | None:
    return (await db.execute(
        select(User).where(and_(User.company_id == company_id, User.external_id == external_id))
    )).scalars().first()


async def upsert_external_driver(db: AsyncSession, company: User, external_id: str, data: dict) -> tuple[User, str]:
    """
    Create or update the company's driver known to its FMS as `external_id`.
    An existing managed driver with the same phone is linked instead of duplicated.
    Returns (driver, "created" | "linked" | "updated"). Caller commits.
    """
    from services.vehicle_class import VEHICLE_TYPES

    external_id = (external_id or "").strip()
    if not external_id or len(external_id) > 100:
        raise HTTPException(status_code=422, detail="external_id must be 1-100 characters")
    vtype = data.get("vehicle_type")
    if vtype and vtype not in VEHICLE_TYPES:
        raise HTTPException(status_code=422, detail=f"vehicle_type must be one of: {', '.join(sorted(VEHICLE_TYPES))}")

    driver = await find_company_driver(db, company.id, external_id)
    action = "updated"
    if not driver and phone_key(data.get("phone")):
        key = phone_key(data.get("phone"))
        mates = (await db.execute(
            select(User).where(and_(User.company_id == company.id, User.external_id.is_(None)))
        )).scalars().all()
        match = [u for u in mates if phone_key(u.phone) == key]
        if len(match) == 1:
            driver, action = match[0], "linked"
            driver.external_id = external_id

    if not driver:
        if not (data.get("name") or "").strip():
            raise HTTPException(status_code=422, detail="name is required for a new driver")
        from dependencies import hash_password
        partners = await company_partners(db, company.id)
        cap = max((p.max_orders_per_driver or 1) for p in partners) if partners else 1
        driver = User(
            email=f"fms-{secrets.token_hex(6)}@drivers.strapq.invalid",
            password_hash=hash_password(secrets.token_urlsafe(24)),   # no usable login
            full_name=data["name"].strip(),
            phone=(data.get("phone") or "").strip(),
            roles=["driver"],
            active_role="driver",
            driver_type="managed",
            company_id=company.id,
            invited_by_provider_id=company.id,
            invitation_accepted=True,
            external_id=external_id,
            fms_only=True,
            driver_status="offline",
            max_active_orders=cap,
            notification_preference="email",
        )
        db.add(driver)
        action = "created"

    if data.get("name"):
        driver.full_name = data["name"].strip()
    if data.get("phone") and action != "linked":
        driver.phone = data["phone"].strip()
    for src, dst in (("vehicle_type", "vehicle_type"), ("vehicle_plate", "vehicle_plate"),
                     ("vehicle_make", "vehicle_make"), ("vehicle_model", "vehicle_model_name")):
        if data.get(src):
            setattr(driver, dst, data[src])
    if data.get("max_active_orders"):
        driver.max_active_orders = max(1, min(int(data["max_active_orders"]), 5))
    if data.get("active") is False:
        driver.driver_status = "offline"
    return driver, action


def driver_view(d: User) -> dict:
    return {
        "id": d.id,
        "external_id": d.external_id,
        "name": d.full_name,
        "phone": d.phone,
        "fms_only": bool(d.fms_only),
        "status": d.driver_status or "offline",
        "vehicle_type": d.vehicle_type,
        "vehicle_plate": d.vehicle_plate,
        "vehicle": " ".join(filter(None, [d.vehicle_make, d.vehicle_model_name])) or None,
        "rating": d.rating,
        "trust_tier": d.trust_tier,
        "total_trips": d.total_trips or 0,
        "last_location": ({"lat": d.current_lat, "lng": d.current_lng,
                           "at": d.last_location_at.isoformat() if d.last_location_at else None}
                          if d.current_lat is not None else None),
    }


# ── Jobs ────────────────────────────────────────────────────────────────────

async def load_company_job(db: AsyncSession, company_id: str, job_id: str) -> tuple[Order, LogisticsPartner]:
    """The order, if it was sent to one of this company's carrier listings (else 404)."""
    order = await db.get(Order, job_id)
    partner = await db.get(LogisticsPartner, order.assigned_partner_id) if order and order.assigned_partner_id else None
    if not order or not partner or partner.user_id != company_id:
        raise HTTPException(status_code=404, detail="Job not found")
    return order, partner


async def assign_driver(db: AsyncSession, order: Order, driver: User) -> Order:
    """FMS picks the driver: give them a live offer, then claim through the normal path."""
    from services.job_claim import claim_order

    if order.assigned_driver_id:
        if order.assigned_driver_id == driver.id:
            return order                                   # repeat call — already theirs
        raise HTTPException(status_code=409, detail="Job already assigned to another driver")
    if order.status in CLOSED:
        raise HTTPException(status_code=409, detail=f"Job is {order.status}")

    now = datetime.now(timezone.utc)
    offer = (await db.execute(
        select(OrderOffer).where(and_(OrderOffer.order_id == order.id, OrderOffer.driver_id == driver.id))
    )).scalar_one_or_none()
    if offer and offer.status == "removed":
        raise HTTPException(status_code=409, detail="The merchant removed this driver from the job")
    if not offer:
        offer = OrderOffer(order_id=order.id, driver_id=driver.id, rank=0, offered_at=now)
        db.add(offer)
    offer.status, offer.reason, offer.responded_at = "offered", "fms_assign", None
    await db.commit()

    try:
        return await claim_order(db, order_id=order.id, driver=driver)
    except HTTPException:
        await db.rollback()
        stale = (await db.execute(
            select(OrderOffer).where(and_(OrderOffer.order_id == order.id, OrderOffer.driver_id == driver.id))
        )).scalar_one_or_none()
        if stale and stale.status == "offered":
            stale.status, stale.responded_at = "expired", datetime.now(timezone.utc)
            await db.commit()
        raise


async def reject_job(db: AsyncSession, order: Order, partner: LogisticsPartner, reason: str | None) -> Order:
    """The carrier can't take it: hand the job back to the merchant to pick another carrier."""
    from sqlalchemy import update
    from dependencies import notify_user
    from services.delivery_completion import append_timeline

    if order.job_accepted_at or order.status in CLOSED:
        raise HTTPException(status_code=409, detail="Job is already under way or closed")
    now = datetime.now(timezone.utc)
    await db.execute(
        update(OrderOffer)
        .where(and_(OrderOffer.order_id == order.id, OrderOffer.status == "offered"))
        .values(status="superseded", reason="carrier_declined", responded_at=now)
        .execution_options(synchronize_session=False)
    )
    order.assigned_partner_id = None
    order.assigned_assets = []
    order.status = "pending"
    order.job_rejected_at = now
    order.rejection_reason = (reason or "Carrier declined")[:255]
    append_timeline(order, "carrier_declined", partner.user_id, order.rejection_reason)
    await db.commit()
    await notify_user(order.merchant_id, "Carrier declined your job",
                      f"{partner.business_name} can't take {order.tracking_code}. Pick another carrier.",
                      f"/orders/{order.id}", db)
    return order
