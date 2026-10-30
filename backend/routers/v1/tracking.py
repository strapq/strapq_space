# /app/backend/routers/v1/tracking.py
# strapQ Public API v1 — Tracking endpoints.
# Wraps internal OrderLocation model + Order status.

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Order, OrderLocation, User
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error

router = APIRouter(prefix="/v1", tags=["Tracking"])


@router.get("/tracking/{tracking_code}", summary="Track a shipment")
async def track_shipment(
    tracking_code: str,
    auth: V1AuthContext = Depends(require_scopes("tracking:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get real-time tracking status for a shipment by tracking code.

    Returns current status, location (if in transit), ETA,
    and the full status timeline.
    """

    result = await db.execute(
        select(Order).where(and_(
            Order.tracking_code == tracking_code,
            Order.merchant_id == auth.user_id,
        ))
    )
    order = result.scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Shipment not found"))

    # Get latest location if in transit
    current_location = None
    eta_minutes = None
    distance_remaining_km = None

    if order.status == "in_transit":
        loc_result = await db.execute(
            select(OrderLocation)
            .where(OrderLocation.order_id == order.id)
            .order_by(OrderLocation.timestamp.desc())
            .limit(1)
        )
        latest_loc = loc_result.scalar_one_or_none()
        if latest_loc:
            current_location = {
                "lat": latest_loc.lat,
                "lng": latest_loc.lng,
                "speed_kmh": latest_loc.speed,
                "heading": latest_loc.heading,
                "updated_at": latest_loc.timestamp.isoformat() if latest_loc.timestamp else None,
            }
            eta_minutes = latest_loc.eta_minutes
            distance_remaining_km = latest_loc.distance_to_destination

    # Get driver info
    driver_info = None
    if order.assigned_driver_id:
        driver_result = await db.execute(
            select(User).where(User.id == order.assigned_driver_id)
        )
        driver = driver_result.scalar_one_or_none()
        if driver:
            vehicle_parts = filter(None, [
                driver.vehicle_make,
                driver.vehicle_model_name,
                f"({driver.vehicle_color})" if driver.vehicle_color else None,
            ])
            driver_info = {
                "name": driver.full_name,
                "phone": driver.phone,
                "vehicle": " ".join(vehicle_parts) or None,
                "rating": driver.rating,
            }

    # Build timeline
    timeline = order.timeline_events or []

    # Map status to human-readable label
    status_labels = {
        "pending": "Pending",
        "matched": "Carrier Assigned",
        "driver_assigned": "Driver Assigned",
        "in_transit": "In Transit",
        "delivered": "Delivered",
        "cancelled": "Cancelled",
    }

    return success({
        "tracking_code": order.tracking_code,
        "status": order.status,
        "status_label": status_labels.get(order.status, order.status.replace("_", " ").title()),
        "pickup_verified": order.pickup_verified,
        "delivery_verified": order.delivery_verified,
        "current_location": current_location,
        "eta_minutes": eta_minutes,
        "distance_remaining_km": distance_remaining_km,
        "timeline": timeline,
        "driver": driver_info,
        "pickup": {
            "address": order.pickup_address,
            "city": order.pickup_city,
            "state": order.pickup_state,
        } if order.pickup_city else None,
        "delivery": {
            "address": order.delivery_address,
            "city": order.delivery_city,
            "state": order.delivery_state,
        } if order.delivery_city else None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
    })


@router.get("/tracking/{tracking_code}/history", summary="Get location history")
async def tracking_history(
    tracking_code: str,
    auth: V1AuthContext = Depends(require_scopes("tracking:read")),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
):
    """
    Get the full GPS location history for a shipment.
    Returns the most recent `limit` location pings (default 50).
    """

    result = await db.execute(
        select(Order).where(and_(
            Order.tracking_code == tracking_code,
            Order.merchant_id == auth.user_id,
        ))
    )
    order = result.scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Shipment not found"))

    loc_result = await db.execute(
        select(OrderLocation)
        .where(OrderLocation.order_id == order.id)
        .order_by(OrderLocation.timestamp.desc())
        .limit(limit)
    )
    locations = loc_result.scalars().all()

    return success({
        "tracking_code": order.tracking_code,
        "total_points": len(locations),
        "locations": [{
            "lat": loc.lat,
            "lng": loc.lng,
            "speed_kmh": loc.speed,
            "heading": loc.heading,
            "phase": loc.phase,
            "eta_minutes": loc.eta_minutes,
            "distance_to_destination_km": loc.distance_to_destination,
            "timestamp": loc.timestamp.isoformat() if loc.timestamp else None,
        } for loc in locations],
    })
