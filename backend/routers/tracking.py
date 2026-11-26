# /app/backend/routers/tracking.py
# Auto-extracted from server.py — Tracking endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from database import get_db
from models import (
    User, Asset, Order, APIKey, Payment, PushSubscription, MobileDevice,
    OrderLocation, LogisticsPartner, PartnerConnection, WalletTransaction,
    StorageBooking, AssetType, AssetStatus, OrderStatus, OrderType,
    TrustTier, PricingModel, RoutingPriority, DeliveryCostBearer,
    PriceAlert, EcommerceIntegration, EcommerceVendor, EcommerceOrder,
    ChatMessage, DeliveryConfirmToken, AssetDocument, IoTSensorReading,
    AssetStaff, PriceNegotiation,
    DeliverySchedule, ScheduleBooking
)
from dependencies import (
    get_current_user, verify_api_key, build_user_response,
    create_access_token, hash_password, verify_password,
    generate_tracking_code, generate_api_key_value, generate_slug,
    calculate_distance, calculate_storage_slots,
    get_slot_reference, notify_user,
    SLOT_MATRIX, VISUAL_PROXY_OPTIONS
)
from schemas import *
from config import (
    SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_HOURS,
    PAYSTACK_SECRET_KEY, PAYSTACK_PUBLIC_KEY,
    VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT,
    logger
)
from services.trust_tier import (
    evaluate_trust_tier, get_user_stats, compute_tier_for_role,
    TIER_ORDER, TIER_LABELS, TIER_COLOURS
)
from services.commission import (
    create_dva_for_user, check_wallet_for_job, deduct_commission
)


from services.driver_location import record_driver_location, TRAIL_STATUSES

router = APIRouter(tags=['Tracking'])

# ==================== LOCATION TRACKING ====================

@router.post("/api/track/{order_id}/location")
async def update_location(
    order_id: str,
    lat: float,
    lng: float,
    speed: Optional[float] = None,
    heading: Optional[float] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Legacy per-order GPS endpoint (prefer POST /api/driver/location, which trails
    every active order). Goes through the same write path, so the driver's own
    position is refreshed for matching too.

    Returns stopped=true once the order is no longer active, so background
    trackers know to stop posting.
    """
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.assigned_driver_id != user.id:
        raise HTTPException(status_code=403, detail="Only the assigned driver can report location for this order")
    if order.status not in TRAIL_STATUSES:
        return {"success": False, "stopped": True, "status": order.status,
                "distance_km": None, "phase": None, "eta_minutes": None}

    result = await record_driver_location(db, user, lat, lng, speed, heading)
    mine = next((o for o in result["active_orders"] if o["order_id"] == order_id), None) or {}
    return {
        "success": True,
        "stopped": False,
        "distance_km": mine.get("distance_km"),
        "phase": mine.get("phase", "unknown"),
        "eta_minutes": mine.get("eta_minutes"),
    }


async def _can_view_order_location(order: Order, user: User) -> bool:
    return (
        user.id in (order.merchant_id, order.assigned_driver_id, order.recipient_user_id)
        or "admin" in (user.roles or [])
    )


@router.get("/api/track/{order_id}/location")
async def get_location(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Latest driver position for an order (sender, recipient, driver or admin only).
    The public tracking page uses GET /api/track/{tracking_code} instead."""
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if not await _can_view_order_location(order, user):
        raise HTTPException(status_code=403, detail="Not authorized for this order")

    result = await db.execute(
        select(OrderLocation).where(OrderLocation.order_id == order_id)
        .order_by(OrderLocation.timestamp.desc()).limit(1)
    )
    location = result.scalar_one_or_none()

    if not location:
        return {"location": None, "message": "No location data"}

    # Suggested client poll interval (seconds): 15s near pickup/drop-off, ≤30s otherwise
    from services.driver_location import tracking_poll_seconds

    return {
        "location": {
            "lat": location.lat,
            "lng": location.lng,
            "speed": location.speed,
            "heading": location.heading
        },
        "distance_km": location.distance_to_destination,
        "phase": location.phase,
        "eta_minutes": location.eta_minutes,
        "poll_interval": tracking_poll_seconds(order, location),
        "timestamp": location.timestamp.isoformat() if location.timestamp else None
    }
