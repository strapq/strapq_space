# /app/backend/routers/recipient_tracker.py
# Tracker page for recipients who are NOT on strapQ (web: /r/{token}).
#
# Public (no account):
#   GET  /api/r/{token}                 is the link valid / closed? (no order details until unlocked)
#   POST /api/r/{token}/unlock {last4}  last 4 digits of the phone the sender entered → access token
#   GET  /api/r/{token}/live            header X-Recipient-Access: <token> → status, driver, GPS, delivery code
# Sender:
#   POST /api/orders/{order_id}/recipient-tracker   {rotate?}  get (or replace) the link to share
#
# The link is created when a driver accepts; after delivery (or cancellation) it only shows "closed".
# 5 wrong tries lock it for 15 minutes. Access tokens are bound to the current link, so rotating
# the link (if it was shared with the wrong person) cuts off everyone who unlocked the old one.

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import Actor, get_actor
from models import Order, OrderLocation, User
from services import recipient_tracker as rt
from services.vehicle_public import public_vehicle
from services.delivery_codes import external_code, issue_codes_for_order, reveal_code

router = APIRouter(tags=["Recipient tracker"])


def _iso(dt):
    return dt.isoformat() if dt else None


async def _by_token(db: AsyncSession, token: str) -> Order:
    order = (await db.execute(select(Order).where(Order.recipient_track_token == token))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="This tracking link is not valid. Ask the sender for a new one.")
    return order


async def _sender_name(db, order: Order) -> Optional[str]:
    sender = await db.get(User, order.merchant_id)
    return (sender.business_name or sender.full_name) if sender else None


def _closed(order: Order, sender_name) -> dict:
    return {"state": "closed", "status": order.status, "tracking_code": order.tracking_code,
            "sender_name": sender_name, "delivered_at": _iso(order.delivery_verified_at),
            "message": ("Your package was delivered. This tracking link is now closed."
                        if order.status != "cancelled" else "This delivery was cancelled by the sender.")}


@router.get("/api/r/{token}")
async def tracker_state(token: str, db: AsyncSession = Depends(get_db)):
    order = await _by_token(db, token)
    name = await _sender_name(db, order)
    if order.status in rt.CLOSED:
        return _closed(order, name)
    return {"state": "locked", "sender_name": name, "locked_for_seconds": rt.locked_for(order),
            "hint": "Enter the last 4 digits of your phone number (the one the sender gave us)."}


class UnlockIn(BaseModel):
    last4: str = Field(..., min_length=4, max_length=8)


@router.post("/api/r/{token}/unlock")
async def tracker_unlock(token: str, body: UnlockIn, db: AsyncSession = Depends(get_db)):
    order = await _by_token(db, token)
    if order.status in rt.CLOSED:
        return _closed(order, await _sender_name(db, order))
    wait = rt.locked_for(order)
    if wait:
        raise HTTPException(status_code=429, detail={
            "code": "locked", "retry_after_seconds": wait,
            "message": f"Too many wrong tries. Try again in {max(1, wait // 60)} minute(s)."})
    ok, left = rt.check_last4(order, body.last4)
    await db.commit()
    if not ok:
        raise HTTPException(status_code=403, detail={
            "code": "wrong_digits", "attempts_left": left,
            "message": ("Those digits don't match." + (f" {left} tries left." if left else
                        f" Locked for {rt.UNLOCK_LOCK_MINUTES} minutes."))})
    return {"state": "unlocked", "access_token": rt.access_token(order), "expires_in_hours": rt.ACCESS_HOURS}


@router.get("/api/r/{token}/live")
async def tracker_live(token: str, x_recipient_access: Optional[str] = Header(None, alias="X-Recipient-Access"),
                       db: AsyncSession = Depends(get_db)):
    order = await _by_token(db, token)
    name = await _sender_name(db, order)
    if order.status in rt.CLOSED:
        return _closed(order, name)
    if not rt.access_ok(order, x_recipient_access):
        raise HTTPException(status_code=401, detail="Unlock the tracker with the last 4 digits of your phone.")

    driver = await db.get(User, order.assigned_driver_id) if order.assigned_driver_id else None
    location = (await db.execute(select(OrderLocation).where(OrderLocation.order_id == order.id)
                                 .order_by(OrderLocation.timestamp.desc()).limit(1))).scalar_one_or_none()
    code = None
    if driver:
        dc = await external_code(db, order)
        if not dc:
            await issue_codes_for_order(db, order)
            await db.commit()
            dc = await external_code(db, order)
        code = reveal_code(dc) if dc else None

    from services.driver_location import tracking_poll_seconds
    return {
        "state": "open",
        "status": order.status,
        "tracking_code": order.tracking_code,
        "sender_name": name,
        "recipient_name": order.off_platform_recipient_name,
        "delivery": {"address": order.delivery_address, "city": order.delivery_city,
                     "lat": order.delivery_lat, "lng": order.delivery_lng},
        "pickup_city": order.pickup_city,
        "pickup_verified": bool(order.pickup_verified),
        "driver": ({"name": (driver.full_name or "Driver").split(" ")[0], "phone": driver.phone,
                    "vehicle_type": driver.vehicle_type, "plate": driver.vehicle_plate,
                    "vehicle": " ".join(p for p in (driver.vehicle_color, driver.vehicle_make, driver.vehicle_model_name) if p) or None,
                    "photo_url": driver.vehicle_photo_url, "rating": driver.rating or 0,
                    "details": public_vehicle(driver)} if driver else None),
        "leg": "to_dropoff" if order.pickup_verified else "to_pickup",
        "location": ({"lat": location.lat, "lng": location.lng,
                      # before pickup the stored distance is to the pickup — don't show it as "to you"
                      "eta_minutes": location.eta_minutes if order.pickup_verified else None,
                      "distance_km": location.distance_to_destination if order.pickup_verified else None,
                      "timestamp": _iso(location.timestamp)}
                     if location else None),
        "delivery_code": code,
        "code_instructions": "Give this code to the driver only after you have checked and received your items.",
        "poll_interval": tracking_poll_seconds(order, location),
    }


class TrackerRequest(BaseModel):
    rotate: bool = False


@router.post("/api/orders/{order_id}/recipient-tracker")
async def sender_tracker_link(order_id: str, body: TrackerRequest = TrackerRequest(),
                              actor: Actor = Depends(get_actor), db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order or order.merchant_id != actor.owner.id or not actor.can("orders:view"):
        raise HTTPException(status_code=404, detail="Order not found")
    mode = rt.recipient_mode(order)
    if mode != "off_platform":
        msg = {"self": "You're the recipient — track it and use your code here.",
               "on_platform": "The recipient is on strapQ and tracks it in their app.",
               "email_only": "Add the recipient's phone number to give them a tracker link."}[mode]
        raise HTTPException(status_code=409, detail={"code": f"recipient_{mode}", "message": msg})
    if order.status in rt.CLOSED:
        raise HTTPException(status_code=409, detail="The delivery is finished — the tracker is closed.")
    if not order.assigned_driver_id:
        raise HTTPException(status_code=409, detail="The tracker link is created once a driver accepts the job.")
    url = rt.ensure_tracker(order, rotate=body.rotate)
    await db.commit()
    return {"url": url, "rotated": body.rotate,
            "share_message": (f"Hi {order.off_platform_recipient_name or ''}, your delivery from "
                              f"{await _sender_name(db, order)} is on the way. Track it and get your delivery code: "
                              f"{url} (enter the last 4 digits of your phone number).").replace("Hi ,", "Hi,")}

