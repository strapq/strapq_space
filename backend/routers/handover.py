# /app/backend/routers/handover.py
# Pickup handover (driver + vendor confirm item count) and delivery-code completion.
#
#   POST /api/orders/{id}/pickup                 driver declares item count at pickup
#   POST /api/orders/{id}/pickup/confirm         vendor (merchant) confirms the same count
#                                                → shipment.picked_up (+ matched → in_transit)
#   GET  /api/orders/{id}/delivery-code          recipient/merchant views their code (never the carrier)
#   POST /api/orders/{id}/delivery-code/reissue  merchant reissues (expired / locked / lost)
#   POST /api/orders/{id}/deliver                assigned driver enters the recipient's code → delivered
#   GET  /api/orders/{id}/handover               handover state for any party (drives the UI)
#   GET  /api/config/public                      public flags (REQUIRE_DELIVERY_CODE, …)

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from config import DELIVERY_CODE_MAX_ATTEMPTS, REQUIRE_DELIVERY_CODE, DELIVERY_CODE_TTL_HOURS
from dependencies import get_current_user, notify_user
from models import User, Order
from services import order_state
from services.delivery_completion import (
    complete_delivery, run_delivery_side_effects, lock_order, append_timeline,
)
from services.delivery_codes import (
    issue_codes_for_order, active_codes, reveal_code, code_state,
    verify_and_consume, send_code_emails,
)

logger = logging.getLogger("strapq")
router = APIRouter(tags=["Delivery Handover"])


class PickupCountRequest(BaseModel):
    item_count: int = Field(..., ge=0, le=100000)


class DeliverWithCodeRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


async def _get_order(db: AsyncSession, order_id: str) -> Order:
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def _is_admin(user: User) -> bool:
    return "admin" in (user.roles or [])


async def _fire(db, order: Order, event: str) -> None:
    try:
        from services.v1.webhook_dispatcher import fire_shipment_event
        await fire_shipment_event(db, user_id=order.merchant_id, event=event, order=order)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Webhook {event} failed for order {order.id}: {exc}")


def handover_summary(order: Order) -> dict:
    """Pickup/delivery handover state embedded in order payloads (no secrets)."""
    return {
        "require_code": REQUIRE_DELIVERY_CODE,
        "pickup_driver_item_count": order.pickup_driver_item_count,
        "pickup_item_count": order.pickup_item_count,
        "pickup_verified": bool(order.pickup_verified),
        "pickup_verified_at": order.pickup_verified_at.isoformat() if order.pickup_verified_at else None,
        "awaiting_vendor_confirmation": (
            order.pickup_driver_item_count is not None and not order.pickup_verified
        ),
    }


@router.get("/api/config/public")
async def public_config():
    """Feature flags the web and mobile clients need before rendering a flow."""
    from config import feature_flags
    from services.vehicle_class import catalog as vehicle_catalog
    return {
        "require_delivery_code": REQUIRE_DELIVERY_CODE,
        "delivery_code_ttl_hours": DELIVERY_CODE_TTL_HOURS,
        "delivery_code_max_attempts": DELIVERY_CODE_MAX_ATTEMPTS,
        "features": feature_flags(),
        "vehicles": vehicle_catalog(),
    }


@router.get("/api/orders/{order_id}/handover")
async def get_handover_state(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Who the caller is on this order and which handover step applies. Never returns the code."""
    order = await _get_order(db, order_id)
    if user.id == order.assigned_driver_id:
        role = "driver"
    elif user.id == order.merchant_id:
        role = "merchant"
    elif user.id == order.recipient_user_id:
        role = "recipient"
    elif _is_admin(user):
        role = "admin"
    else:
        raise HTTPException(status_code=403, detail="Not a party to this order")

    open_ = order.status not in order_state.CLOSED_STATUSES
    summary = handover_summary(order)
    return {
        "order_id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "viewer_role": role,
        **summary,
        "can_declare_pickup": role == "driver" and open_ and not order.pickup_verified
            and order.status in (order_state.MATCHED, order_state.IN_TRANSIT),
        "can_confirm_pickup": role in ("merchant", "admin") and open_ and summary["awaiting_vendor_confirmation"],
        "can_enter_code": role == "driver" and order.status == order_state.IN_TRANSIT,
        "can_view_code": role in ("merchant", "recipient", "admin") and open_ and bool(order.assigned_driver_id),
        "can_reissue_code": role in ("merchant", "admin") and open_ and bool(order.assigned_driver_id),
        "can_release": role == "driver" and open_ and not order.pickup_verified
            and order.status in (order_state.MATCHED, order_state.IN_TRANSIT),
        # Sender-side only: lets the merchant share tracking + code with an off-platform recipient
        "recipient_name": order.off_platform_recipient_name if role in ("merchant", "admin") else None,
        "recipient_phone": order.off_platform_recipient_phone if role in ("merchant", "admin") else None,
    }


# ── Pickup handover ─────────────────────────────────────────────────────────

@router.post("/api/orders/{order_id}/pickup")
async def driver_pickup(
    order_id: str,
    body: PickupCountRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Driver at the vendor declares how many items they are collecting."""
    order = await lock_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.assigned_driver_id != user.id:
        raise HTTPException(status_code=403, detail="Only the assigned driver can record pickup")
    if order.pickup_verified:
        raise HTTPException(status_code=409, detail="Pickup already confirmed")
    if order.status not in (order_state.MATCHED, order_state.IN_TRANSIT):
        raise HTTPException(status_code=409, detail=f"Pickup not possible while order is '{order.status}'")

    order.pickup_driver_item_count = body.item_count
    append_timeline(order, "pickup_declared", user.id, f"driver counted {body.item_count} item(s)")
    await db.commit()

    await notify_user(order.merchant_id, "Driver at pickup",
        f"Driver is collecting {body.item_count} item(s) for {order.tracking_code}. Confirm the count to release the goods.",
        f"/orders/{order.id}", db)
    return {"status": "awaiting_vendor_confirmation", "driver_item_count": body.item_count}


@router.post("/api/orders/{order_id}/pickup/confirm")
async def vendor_confirm_pickup(
    order_id: str,
    body: PickupCountRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Vendor/merchant confirms the item count. Must match the driver's count."""
    order = await lock_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.merchant_id != user.id and not _is_admin(user):
        raise HTTPException(status_code=403, detail="Only the vendor can confirm pickup")
    if order.pickup_verified:
        raise HTTPException(status_code=409, detail="Pickup already confirmed")
    if order.pickup_driver_item_count is None:
        raise HTTPException(status_code=409, detail="The driver has not declared the item count yet")
    if body.item_count != order.pickup_driver_item_count:
        raise HTTPException(
            status_code=409,
            detail=f"Count mismatch: driver declared {order.pickup_driver_item_count}, you entered {body.item_count}. "
                   "Recount together; the driver can resubmit.",
        )

    now = datetime.now(timezone.utc)
    order.pickup_verified = True
    order.pickup_verified_at = now
    order.pickup_item_count = body.item_count
    order.pickup_confirmed_by = user.id
    append_timeline(order, "picked_up", user.id, f"vendor confirmed {body.item_count} item(s)")

    moved = False
    if order.status == order_state.MATCHED:
        order_state.assert_transition(order.status, order_state.IN_TRANSIT)
        order.status = order_state.IN_TRANSIT
        append_timeline(order, order_state.IN_TRANSIT, user.id)
        moved = True

    # Make sure the recipient has a code before the goods leave
    issued = await issue_codes_for_order(db, order)
    await db.commit()

    await send_code_emails(order, issued, db=db)
    await _fire(db, order, "shipment.picked_up")
    if moved:
        await _fire(db, order, "shipment.in_transit")
    if order.assigned_driver_id:
        await notify_user(order.assigned_driver_id, "Pickup confirmed",
            f"{body.item_count} item(s) released for {order.tracking_code}. Head to the drop-off.", "/driver", db)
    return {"status": order.status, "item_count": body.item_count, "picked_up_at": now.isoformat()}


# ── Delivery code ───────────────────────────────────────────────────────────

@router.get("/api/orders/{order_id}/delivery-code")
async def get_delivery_code(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The recipient's (or merchant's) code to read to the driver. Never shown to the carrier."""
    order = await _get_order(db, order_id)
    if order.assigned_driver_id == user.id:
        raise HTTPException(status_code=403, detail="The driver cannot view the delivery code")
    is_recipient = user.id in (order.recipient_user_id, order.merchant_id)
    if not is_recipient and not _is_admin(user):
        raise HTTPException(status_code=403, detail="Not a recipient of this order")
    if order.status in order_state.CLOSED_STATUSES:
        return {"status": order.status, "code": None}

    codes = await active_codes(db, order.id)
    if not codes and order.assigned_driver_id:
        issued = await issue_codes_for_order(db, order)  # lazy issue for orders assigned via other paths
        await db.commit()
        await send_code_emails(order, issued, db=db)
        codes = [dc for dc, _ in issued]
    if not codes:
        return {"status": "not_issued", "code": None, "detail": "A code is issued once a driver is assigned."}

    mine = next((c for c in codes if c.recipient_user_id == user.id), codes[0])
    state = code_state(mine)
    return {
        "status": state,
        "code": reveal_code(mine) if state == "active" else None,
        "expires_at": mine.expires_at.isoformat() if mine.expires_at else None,
        "attempts_left": max(0, DELIVERY_CODE_MAX_ATTEMPTS - (mine.attempts or 0)),
    }


@router.post("/api/orders/{order_id}/delivery-code/reissue")
async def reissue_delivery_code(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Merchant revokes the current code(s) and issues fresh ones (e.g. after a lockout)."""
    order = await lock_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.merchant_id != user.id and not _is_admin(user):
        raise HTTPException(status_code=403, detail="Only the merchant can reissue the delivery code")
    if order.status in order_state.CLOSED_STATUSES:
        raise HTTPException(status_code=409, detail=f"Order is already {order.status}")

    issued = await issue_codes_for_order(db, order, reissue=True)
    await db.commit()
    await send_code_emails(order, issued, db=db)
    return {"status": "reissued", "recipients": len(issued)}


@router.post("/api/orders/{order_id}/deliver")
async def deliver_with_code(
    order_id: str,
    body: DeliverWithCodeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Assigned driver enters the recipient's code to complete the delivery."""
    order = await lock_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.assigned_driver_id != user.id:
        raise HTTPException(status_code=403, detail="Only the assigned driver can complete this delivery")
    if order.status in (order_state.DELIVERED, order_state.COMPLETED):
        return {"status": order.status, "message": "Already delivered"}
    if order.status != order_state.IN_TRANSIT:
        raise HTTPException(status_code=409, detail=f"Order must be in transit to deliver (currently '{order.status}')")

    await verify_and_consume(db, order_id, body.code)   # raises on wrong / locked / expired
    order, changed = await complete_delivery(db, order_id, actor_id=user.id, method="delivery_code")
    if changed:
        await run_delivery_side_effects(order, db, "✅ Delivered — recipient code verified by the driver.")
    return {"status": order.status, "delivered_at": order.delivery_verified_at.isoformat() if order.delivery_verified_at else None}
