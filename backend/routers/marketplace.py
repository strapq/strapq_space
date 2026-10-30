# /app/backend/routers/marketplace.py
# Auto-extracted from server.py — Marketplace endpoints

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

import math

router = APIRouter(tags=['Marketplace'])

# ==================== MARKETPLACE ====================

@router.get("/api/marketplace/assets")
async def marketplace_list(
    state: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    asset_type: Optional[str] = Query(None),
    rental_mode: Optional[str] = Query(None, description="full | co_host | shared_slot"),
    min_rating: Optional[float] = Query(None),
    radius_km: Optional[float] = Query(None, description="Radius in km — requires lat & lng"),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Public marketplace: browse storage assets available for rent.
    Supports filter by state, city, asset type, rental mode, vetting status, and radius.
    Radius search uses Haversine formula — no PostGIS required.
    """
    STORAGE_TYPES = {"warehouse", "dark_store", "cold_storage", "fulfillment_centre", "mini_storage"}
    query = select(Asset).where(
        and_(
            Asset.status == "available",
            Asset.asset_type.in_(STORAGE_TYPES),
            Asset.vetting_status.in_(["virtually_vetted", "inspected"]),
        )
    )
    if state:
        query = query.where(Asset.state.ilike(f"%{state}%"))
    if city:
        query = query.where(Asset.city.ilike(f"%{city}%"))
    if asset_type:
        query = query.where(Asset.asset_type == asset_type)
    if rental_mode:
        query = query.where(Asset.rental_mode == rental_mode)

    result = await db.execute(query)
    assets = result.scalars().all()

    # Radius filter (Haversine) — applied in Python since no PostGIS
    if radius_km and lat is not None and lng is not None:
        R = 6371  # Earth radius km
        def haversine(a_lat, a_lng):
            if a_lat is None or a_lng is None:
                return float('inf')
            dlat = math.radians(a_lat - lat)
            dlng = math.radians(a_lng - lng)
            a = math.sin(dlat/2)**2 + math.cos(math.radians(lat)) * math.cos(math.radians(a_lat)) * math.sin(dlng/2)**2
            return R * 2 * math.asin(math.sqrt(a))
        assets = [a for a in assets if haversine(a.lat, a.lng) <= radius_km]

    # Rating filter (from asset owner's rating)
    # min_rating filter is a UX filter — we approximate from is_trusted + vetting_score
    if min_rating:
        assets = [a for a in assets if (a.vetting_score or 0) >= min_rating * 15]

    return [{
        "id": a.id,
        "name": a.name,
        "asset_type": a.asset_type,
        "description": a.description,
        "state": a.state,
        "city": a.city,
        "address": a.address,
        "lat": a.lat,
        "lng": a.lng,
        "floor_area_sqm": a.floor_area_sqm,
        "volume_cbm": a.volume_cbm,
        "capacity_mt": a.capacity_mt,
        "available_slots": a.available_slots,
        "total_slots": a.total_slots,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "allowed_items": a.allowed_items or [],
        "price_per_day": a.price_per_day,
        "price_per_slot": a.price_per_slot,
        "features": a.features or [],
        "photos": a.photos or [],
        "video_url": a.video_url,
        "vetting_status": a.vetting_status,
        "vetting_score": a.vetting_score,
        "rental_mode": a.rental_mode,
        "min_booking_days": a.min_booking_days,
        "occupancy_pct": a.occupancy_pct,
        "is_trusted": a.is_trusted,
        "temperature": a.temperature,
    } for a in assets]


@router.get("/api/marketplace/states")
async def marketplace_states(db: AsyncSession = Depends(get_db)):
    """Return distinct Nigerian states that have at least one vetted marketplace asset."""
    result = await db.execute(
        select(Asset.state).where(
            and_(
                Asset.status == "available",
                Asset.vetting_status.in_(["virtually_vetted", "inspected"]),
                Asset.state.isnot(None)
            )
        ).distinct()
    )
    states = sorted([r[0] for r in result.fetchall() if r[0]])
    return {"states": states}


@router.get("/api/marketplace/assets/{asset_id}")
async def marketplace_detail(asset_id: str, db: AsyncSession = Depends(get_db)):
    """Full details for a single marketplace asset (public)."""
    result = await db.execute(select(Asset).where(Asset.id == asset_id))
    a = result.scalar_one_or_none()
    if not a or a.vetting_status not in ("virtually_vetted", "inspected"):
        raise HTTPException(status_code=404, detail="Asset not found in marketplace")

    # Fetch approved documents for display (no private docs)
    docs_result = await db.execute(
        select(AssetDocument).where(
            and_(AssetDocument.asset_id == asset_id, AssetDocument.status == "approved")
        )
    )
    docs = docs_result.scalars().all()
    public_doc_types = {"exterior_photo", "interior_photo", "video_walkthrough", "floor_plan"}

    return {
        "id": a.id,
        "name": a.name,
        "asset_type": a.asset_type,
        "description": a.description,
        "state": a.state, "city": a.city, "address": a.address,
        "lat": a.lat, "lng": a.lng,
        "floor_area_sqm": a.floor_area_sqm,
        "volume_cbm": a.volume_cbm,
        "capacity_mt": a.capacity_mt,
        "available_slots": a.available_slots,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "allowed_items": a.allowed_items or [],
        "price_per_day": a.price_per_day,
        "price_per_slot": a.price_per_slot,
        "features": a.features or [],
        "photos": a.photos or [],
        "video_url": a.video_url,
        "vetting_status": a.vetting_status,
        "vetting_score": a.vetting_score,
        "rental_mode": a.rental_mode,
        "min_booking_days": a.min_booking_days,
        "is_trusted": a.is_trusted,
        "temperature": a.temperature,
        "documents": [
            {"doc_type": d.doc_type, "file_url": d.file_url}
            for d in docs if d.doc_type in public_doc_types
        ],
    }


