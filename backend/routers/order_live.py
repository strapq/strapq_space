# /app/backend/routers/order_live.py
# One call for the "live order" screen (web TrackingPage panel + driver views):
#
#   GET /api/orders/{order_id}/live
#
# Who can call: the sender (or a team member acting for the business with orders:view),
# the assigned driver, the registered recipient, or a strapQ admin.
# Returns the driver (contact details only once a driver has accepted), the latest GPS point,
# pickup / drop-off coordinates for the map, how the driver will be paid (cash / transfer)
# and chat state. The PUBLIC page (GET /api/track/{tracking_code}) shows no coordinates.

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func, and_, not_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import Actor, get_actor
from models import ChatMessage, Order, OrderLocation, User
from services import recipient_tracker as rt
from services import upfront as upfront_rules
from services.vehicle_public import public_vehicle

router = APIRouter(tags=["Tracking"])

CLOSED = ("delivered", "completed", "cancelled")


def order_role(order: Order, actor: Actor) -> Optional[str]:
    """sender | driver | recipient | admin (None = no access)."""
    user = actor.user
    if actor.owner.id == order.merchant_id and actor.can("orders:view"):
        return "sender"
    if user.id == order.assigned_driver_id:
        return "driver"
    if order.recipient_user_id and user.id == order.recipient_user_id:
        return "recipient"
    if "admin" in (user.roles or []):
        return "admin"
    return None


def _iso(dt):
    return dt.isoformat() if dt else None


@router.get("/api/orders/{order_id}/live")
async def live_order(order_id: str, actor: Actor = Depends(get_actor), db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    role = order_role(order, actor)
    if not role:
        raise HTTPException(status_code=403, detail="Not a party to this order")

    location = (await db.execute(
        select(OrderLocation).where(OrderLocation.order_id == order.id)
        .order_by(OrderLocation.timestamp.desc()).limit(1)
    )).scalar_one_or_none()

    driver = await db.get(User, order.assigned_driver_id) if order.assigned_driver_id else None
    accepted = bool(order.job_accepted_at and driver)

    # Where the driver is and how far from the CURRENT target: the pickup until pickup is confirmed
    # (the sender watches the driver come to them), then the drop-off. Falls back to the driver's
    # last known position (availability ping) until their first trail point for this order.
    from datetime import datetime, timedelta, timezone
    from dependencies import calculate_distance
    from services.driver_location import current_leg, current_target, AVG_SPEED_KMH
    pos = None
    if accepted and order.status not in CLOSED:
        if location:
            pos = {"lat": location.lat, "lng": location.lng, "heading": location.heading,
                   "speed": location.speed, "timestamp": location.timestamp}
        elif driver.current_lat is not None and driver.last_location_at:
            seen = driver.last_location_at if driver.last_location_at.tzinfo else driver.last_location_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - seen < timedelta(minutes=30):
                pos = {"lat": driver.current_lat, "lng": driver.current_lng, "heading": None,
                       "speed": None, "timestamp": seen}
    leg = current_leg(order)
    if pos:
        tlat, tlng = current_target(order)
        dist = calculate_distance(pos["lat"], pos["lng"], tlat, tlng) if tlat is not None and tlng is not None else None
        pos.update(leg=leg, distance_km=round(dist, 2) if dist is not None else None,
                   eta_minutes=max(1, int(round(dist / AVG_SPEED_KMH * 60))) if dist is not None else None)
    sender = await db.get(User, order.merchant_id)

    # read_by is a JSON list — count unread in Python for portability (SQLite / Postgres)
    msgs = (await db.execute(select(ChatMessage.read_by, ChatMessage.sender_id).where(
        ChatMessage.order_id == order.id))).all()
    unread = sum(1 for read_by, sender_id in msgs if sender_id != actor.user.id and actor.user.id not in (read_by or []))

    from services.driver_location import tracking_poll_seconds
    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "my_role": role,
        "pickup": {"address": order.pickup_address, "city": order.pickup_city, "state": order.pickup_state,
                   "lat": order.pickup_lat, "lng": order.pickup_lng},
        "delivery": {"address": order.delivery_address, "city": order.delivery_city, "state": order.delivery_state,
                     "lat": order.delivery_lat, "lng": order.delivery_lng},
        "recipient": {"name": order.off_platform_recipient_name, "phone": order.off_platform_recipient_phone}
        if role in ("driver", "sender", "admin") else None,
        "sender": {"name": (sender.business_name or sender.full_name) if sender else None,
                   "phone": sender.phone if (sender and role in ("driver", "admin")) else None},
        "driver": ({
            "name": driver.full_name,
            "phone": driver.phone,
            "rating": driver.rating or 0,
            "vehicle_type": driver.vehicle_type,
            "vehicle": " ".join(p for p in (driver.vehicle_color, driver.vehicle_make, driver.vehicle_model_name) if p) or None,
            "plate": driver.vehicle_plate,
            "fuel_type": driver.vehicle_fuel_type,
            "color": driver.vehicle_color,
            "seats": driver.vehicle_seats,
            "body_type": driver.vehicle_body_type,
            "details": public_vehicle(driver),
            "photo_url": driver.vehicle_photo_url,
        } if accepted else None),
        "leg": leg if accepted else None,                 # to_pickup | to_dropoff
        "location": ({**pos, "timestamp": _iso(pos["timestamp"])} if pos else None),
        "payment": {
            "method": order.payment_method or "cash",
            "delivery_fee": order.delivery_fee or order.total_price or 0,
            "bearer": order.payment_bearer or "sender",
            "can_change": role == "sender" and order.status not in CLOSED,
            # driver's upfront condition (paid before pickup) and whether the driver confirmed it
            **upfront_rules.order_view(order),
            "can_confirm_upfront": role == "driver" and bool(order.upfront_percent) and not order.upfront_paid_at
                                   and order.status not in CLOSED,
        },
        "chat": {"enabled": accepted and order.status != "cancelled", "unread": unread},
        # self | on_platform | off_platform | email_only — drives the "recipient" box on the panel
        "recipient_mode": rt.recipient_mode(order),
        "recipient_tracker": ({"url": rt.tracker_url(order), "unlock": "last 4 digits of the recipient's phone"}
                              if role in ("sender", "admin") and order.recipient_track_token
                              and order.status not in CLOSED else None),
        # the sender (when receiving it themselves) and an on-platform recipient read the code here
        "can_view_code": accepted and order.status not in CLOSED and (
            (role == "sender" and rt.recipient_mode(order) in ("self", "off_platform", "email_only"))
            or role == "recipient"),
        "pickup_verified": bool(order.pickup_verified),
        "poll_interval": tracking_poll_seconds(order, location),
        "accepted_at": _iso(order.job_accepted_at),
        "delivered_at": _iso(order.delivery_verified_at),
        "created_at": _iso(order.created_at),
    }


@router.post("/api/orders/{order_id}/upfront-received")
async def confirm_upfront_received(order_id: str, actor: Actor = Depends(get_actor),
                                   db: AsyncSession = Depends(get_db)):
    """Assigned driver confirms the sender paid the agreed upfront amount."""
    from datetime import datetime, timezone
    from dependencies import notify_user
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.assigned_driver_id != actor.user.id or not order.job_accepted_at:
        raise HTTPException(status_code=403, detail="Only the assigned driver can confirm this")
    if not order.upfront_percent:
        raise HTTPException(status_code=400, detail="This delivery has no upfront payment")
    if order.status in CLOSED:
        raise HTTPException(status_code=409, detail="This delivery is closed")
    if not order.upfront_paid_at:
        order.upfront_paid_at = datetime.now(timezone.utc)
        await db.commit()
        await notify_user(order.merchant_id, "Upfront payment received ✅",
                          f"Your driver confirmed the upfront payment for {order.tracking_code}.",
                          f"/track/{order.tracking_code}", db)
    return {"status": "confirmed", **upfront_rules.order_view(order)}
