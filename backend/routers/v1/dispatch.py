# /app/backend/routers/v1/dispatch.py
# strapQ Public API v1 — Dispatch for carriers that run their own fleet system (FMS).
#
#   GET  /v1/dispatch/jobs?status=offered|active|completed|cancelled|all
#   GET  /v1/dispatch/jobs/{id}
#   POST /v1/dispatch/jobs/{id}/assign   {external_driver_id | driver_id}
#   POST /v1/dispatch/jobs/{id}/reject   {reason}
#   POST /v1/dispatch/jobs/{id}/status   {status: picked_up, item_count} | {status: delivered, code}
#
# Jobs are orders sent to one of the caller's carrier listings. Handover rules are the
# same as in the driver app: the vendor confirms the pickup count, and "delivered"
# needs the recipient's 6-digit code (strapQ never shares it with the carrier).

from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from config import REQUIRE_DELIVERY_CODE
from database import get_db
from models import User, Order
from services import fms, order_state
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, paginated_list

router = APIRouter(prefix="/v1", tags=["Dispatch"])

JOB_FILTERS = ("offered", "active", "completed", "cancelled", "all")


async def _job_out(db: AsyncSession, order: Order, partner=None) -> dict:
    driver = await db.get(User, order.assigned_driver_id) if order.assigned_driver_id else None
    return fms.job_payload(order, partner, driver)


@router.get("/dispatch/jobs", summary="Jobs sent to your company")
async def list_jobs(
    auth: V1AuthContext = Depends(require_scopes("dispatch:read")),
    db: AsyncSession = Depends(get_db),
    status: str = Query("offered", description="offered | active | completed | cancelled | all"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """`offered` = waiting for you to assign a driver. Poll this if you don't use webhooks."""
    if status not in JOB_FILTERS:
        raise HTTPException(status_code=422, detail=f"status must be one of: {', '.join(JOB_FILTERS)}")
    partners = {p.id: p for p in await fms.company_partners(db, auth.user_id)}
    if not partners:
        return paginated_list([], 0, page, per_page)

    q = select(Order).where(Order.assigned_partner_id.in_(list(partners)))
    if status == "offered":
        q = q.where(and_(Order.job_accepted_at.is_(None), Order.status.notin_(fms.CLOSED)))
    elif status == "active":
        q = q.where(and_(Order.job_accepted_at.isnot(None), Order.status.notin_(fms.CLOSED)))
    elif status == "completed":
        q = q.where(Order.status.in_(("delivered", "completed")))
    elif status == "cancelled":
        q = q.where(Order.status == "cancelled")

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar() or 0
    rows = (await db.execute(
        q.order_by(Order.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    )).scalars().all()
    items = [await _job_out(db, o, partners.get(o.assigned_partner_id)) for o in rows]
    return paginated_list(items, total, page, per_page)


@router.get("/dispatch/jobs/{job_id}", summary="One job")
async def get_job(
    job_id: str,
    auth: V1AuthContext = Depends(require_scopes("dispatch:read")),
    db: AsyncSession = Depends(get_db),
):
    order, partner = await fms.load_company_job(db, auth.user_id, job_id)
    return success(await _job_out(db, order, partner))


class AssignRequest(BaseModel):
    external_driver_id: Optional[str] = None   # your FMS driver ID (synced via PUT /v1/fleet/drivers/{id})
    driver_id: Optional[str] = None            # or the strapQ driver ID


@router.post("/dispatch/jobs/{job_id}/assign", summary="Assign one of your drivers")
async def assign_job(
    job_id: str,
    data: AssignRequest,
    auth: V1AuthContext = Depends(require_scopes("dispatch:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    First claim wins — if a strapQ app driver (hybrid mode) took it a moment earlier
    you get 409. Repeating the call for the same driver is safe.
    """
    order, partner = await fms.load_company_job(db, auth.user_id, job_id)
    if data.external_driver_id:
        driver = await fms.find_company_driver(db, auth.user_id, data.external_driver_id)
    elif data.driver_id:
        driver = await db.get(User, data.driver_id)
        if driver and driver.company_id != auth.user_id and driver.id != auth.user_id:
            driver = None
    else:
        raise HTTPException(status_code=422, detail="Send external_driver_id or driver_id")
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found in your fleet — sync it first")

    order = await fms.assign_driver(db, order, driver)
    await db.refresh(order)
    return success(await _job_out(db, order, partner))


class RejectRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=255)


@router.post("/dispatch/jobs/{job_id}/reject", summary="Decline a job")
async def reject_job(
    job_id: str,
    data: RejectRequest,
    auth: V1AuthContext = Depends(require_scopes("dispatch:write")),
    db: AsyncSession = Depends(get_db),
):
    """Only before a driver is assigned. The merchant is told to pick another carrier."""
    order, partner = await fms.load_company_job(db, auth.user_id, job_id)
    await fms.reject_job(db, order, partner, data.reason)
    return success({"job_id": order.id, "status": "declined"})


class StatusRequest(BaseModel):
    status: str                                       # picked_up | delivered
    item_count: Optional[int] = Field(None, ge=0, le=100000)
    code: Optional[str] = Field(None, pattern=r"^\d{6}$")


@router.post("/dispatch/jobs/{job_id}/status", summary="Pickup / delivery update from your driver")
async def update_job_status(
    job_id: str,
    data: StatusRequest,
    auth: V1AuthContext = Depends(require_scopes("dispatch:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    - `picked_up` + `item_count`: your driver's count at the vendor. The vendor confirms
      the same count in strapQ, then the job moves to `in_transit`.
    - `delivered` + `code`: the 6-digit code the recipient reads to your driver.
    """
    from dependencies import notify_user
    from services.delivery_completion import (
        lock_order, append_timeline, complete_delivery, run_delivery_side_effects,
    )
    from services.delivery_codes import verify_and_consume

    order, partner = await fms.load_company_job(db, auth.user_id, job_id)
    if not order.assigned_driver_id:
        raise HTTPException(status_code=409, detail="Assign a driver first")
    actor = order.assigned_driver_id

    if data.status == "picked_up":
        if data.item_count is None:
            raise HTTPException(status_code=422, detail="item_count is required for picked_up")
        order = await lock_order(db, order.id)
        if order.pickup_verified:
            return success({**(await _job_out(db, order, partner)), "message": "Pickup already confirmed"})
        if order.status not in (order_state.MATCHED, order_state.IN_TRANSIT):
            raise HTTPException(status_code=409, detail=f"Pickup not possible while job is '{order.status}'")
        order.pickup_driver_item_count = data.item_count
        append_timeline(order, "pickup_declared", actor, f"fleet system: {data.item_count} item(s)")
        await db.commit()
        await notify_user(order.merchant_id, "Driver at pickup",
            f"Driver is collecting {data.item_count} item(s) for {order.tracking_code}. "
            "Confirm the count to release the goods.", f"/orders/{order.id}", db)
        return success({**(await _job_out(db, order, partner)), "awaiting_vendor_confirmation": True})

    if data.status == "delivered":
        if order.status in (order_state.DELIVERED, order_state.COMPLETED):
            return success({**(await _job_out(db, order, partner)), "message": "Already delivered"})
        if order.status != order_state.IN_TRANSIT:
            raise HTTPException(status_code=409,
                detail=f"Job must be in transit (vendor-confirmed pickup) to deliver — currently '{order.status}'")
        if data.code:
            await verify_and_consume(db, order.id, data.code)     # raises on wrong / locked / expired
        elif REQUIRE_DELIVERY_CODE:
            raise HTTPException(status_code=422, detail="code is required — ask the recipient for their delivery code")
        order, changed = await complete_delivery(db, order.id, actor_id=actor,
                                                 method="delivery_code" if data.code else "fleet_system")
        if changed:
            await run_delivery_side_effects(order, db, "✅ Delivered — confirmed through the carrier's fleet system.")
        return success(await _job_out(db, order, partner))

    raise HTTPException(status_code=422, detail="status must be picked_up or delivered")
