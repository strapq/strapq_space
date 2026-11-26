# /app/backend/services/driver_location.py
# One GPS write path for drivers (web app, mobile app, background task).
#
# Every fix:
#   1. refreshes the driver's own position (used by the matcher; stale after 30 min)
#   2. appends a trail point (OrderLocation) to EVERY active order the driver carries,
#      so multi-order drivers are tracked on all of them, not just one.
#
# POST /api/driver/location and the legacy POST /api/track/{order_id}/location both
# go through record_driver_location().

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Order, OrderLocation
from dependencies import calculate_distance

# Orders that are accepted but not finished — the ones a trail is useful for
TRAIL_STATUSES = ("matched", "in_transit")

AVG_SPEED_KMH = 30.0


def _phase(distance_km: Optional[float]) -> str:
    if distance_km is None:
        return "unknown"
    if distance_km < 1:
        return "nearby"
    if distance_km <= 10:
        return "approaching"
    if distance_km <= 100:
        return "en_route"
    if distance_km <= 500:
        return "far"
    return "very_far"


# Suggested client poll intervals (seconds) for tracking views — near real-time
NEAR_POLL_SECONDS = 15      # active order, driver near pickup or drop-off
ACTIVE_POLL_SECONDS = 25    # active order, driver en route
IDLE_POLL_SECONDS = 30      # waiting for a driver / closed
NEAR_PICKUP_KM = 3.0


def tracking_poll_seconds(order: Order, location: Optional[OrderLocation] = None) -> int:
    """15s while an accepted order's driver is near the pickup or the destination,
    25s otherwise while active, 30s when no driver is moving it (never minutes)."""
    if order.status not in TRAIL_STATUSES:
        return IDLE_POLL_SECONDS
    if location is None:
        return ACTIVE_POLL_SECONDS
    if location.phase in ("nearby", "approaching"):
        return NEAR_POLL_SECONDS
    if (not order.pickup_verified and order.pickup_lat is not None and order.pickup_lng is not None
            and location.lat is not None and location.lng is not None):
        try:
            if calculate_distance(location.lat, location.lng, order.pickup_lat, order.pickup_lng) <= NEAR_PICKUP_KM:
                return NEAR_POLL_SECONDS
        except Exception:
            pass
    return ACTIVE_POLL_SECONDS


def current_leg(order: Order) -> str:
    """to_pickup until the vendor confirms the pickup, then to_dropoff."""
    return "to_dropoff" if order.pickup_verified else "to_pickup"


def current_target(order: Order) -> tuple:
    if current_leg(order) == "to_pickup" and order.pickup_lat is not None and order.pickup_lng is not None:
        return order.pickup_lat, order.pickup_lng
    return order.delivery_lat, order.delivery_lng


def payout_for(fee) -> dict:
    """What a driver nets on a job: the fee minus strapQ's commission (charged to their wallet)."""
    from services.commission import COMMISSION_RATE
    fee = float(fee or 0)
    commission = round(fee * COMMISSION_RATE, 2)
    return {"commission": commission, "driver_payout": round(fee - commission, 2), "commission_rate": COMMISSION_RATE}


async def active_orders_for(db: AsyncSession, driver_id: str) -> list[Order]:
    rows = await db.execute(
        select(Order).where(and_(
            Order.assigned_driver_id == driver_id,
            Order.job_accepted_at.isnot(None),
            Order.status.in_(TRAIL_STATUSES),
        ))
    )
    return list(rows.scalars().all())


async def record_driver_location(
    db: AsyncSession,
    user: User,
    lat: float,
    lng: float,
    speed: Optional[float] = None,
    heading: Optional[float] = None,
) -> dict:
    """Update the driver's position and trail every active order. Commits."""
    now = datetime.now(timezone.utc)
    user.current_lat = lat
    user.current_lng = lng
    user.last_location_at = now

    orders = []
    for order in await active_orders_for(db, user.id):
        # Leg 1 (accepted, not yet picked up): distance/ETA to the PICKUP — the sender watches the
        # driver come to them. Leg 2 (after pickup): to the drop-off.
        target_lat, target_lng = current_target(order)
        distance_km = None
        if target_lat is not None and target_lng is not None:
            distance_km = calculate_distance(lat, lng, target_lat, target_lng)
        eta = int(round(distance_km / AVG_SPEED_KMH * 60)) if distance_km is not None else None
        phase = _phase(distance_km)
        db.add(OrderLocation(
            order_id=order.id, lat=lat, lng=lng, speed=speed, heading=heading,
            distance_to_destination=distance_km, phase=phase, eta_minutes=eta,
        ))
        orders.append({
            "order_id": order.id,
            "tracking_code": order.tracking_code,
            "status": order.status,
            "distance_km": round(distance_km, 2) if distance_km is not None else None,
            "eta_minutes": eta,
            "phase": phase,
            "leg": current_leg(order),
        })

    await db.commit()
    return {"timestamp": now.isoformat(), "active_orders": orders}
