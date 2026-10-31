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
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.assigned_driver_id != user.id and "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Only the assigned driver can report location for this order")
    
    # Calculate distance to destination
    distance_km = None
    if order.delivery_lat and order.delivery_lng:
        distance_km = calculate_distance(lat, lng, order.delivery_lat, order.delivery_lng)
    
    # Determine phase based on distance
    phase = "unknown"
    if distance_km is not None:
        if distance_km < 1:
            phase = "nearby"
        elif distance_km <= 10:
            phase = "approaching"
        elif distance_km <= 100:
            phase = "en_route"
        elif distance_km <= 500:
            phase = "far"
        else:
            phase = "very_far"
    
    # Calculate ETA (rough estimate: 30 km/h average)
    eta_minutes = int(distance_km / 0.5) if distance_km else None
    
    location = OrderLocation(
        order_id=order_id,
        lat=lat,
        lng=lng,
        speed=speed,
        heading=heading,
        distance_to_destination=distance_km,
        phase=phase,
        eta_minutes=eta_minutes
    )
    
    db.add(location)
    await db.commit()
    
    return {
        "success": True,
        "distance_km": round(distance_km, 2) if distance_km else None,
        "phase": phase,
        "eta_minutes": eta_minutes
    }

@router.get("/api/track/{order_id}/location")
async def get_location(order_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(OrderLocation).where(OrderLocation.order_id == order_id)
        .order_by(OrderLocation.timestamp.desc()).limit(1)
    )
    location = result.scalar_one_or_none()
    
    if not location:
        return {"location": None, "message": "No location data"}
    
    # Get poll interval based on phase
    poll_intervals = {
        "nearby": 90,
        "approaching": 900,
        "en_route": 9000,
        "far": 120000,
        "very_far": 1200000
    }
    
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
        "poll_interval": poll_intervals.get(location.phase, 90),
        "timestamp": location.timestamp.isoformat() if location.timestamp else None
    }


