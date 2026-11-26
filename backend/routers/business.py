# /app/backend/routers/business.py
# Auto-extracted from server.py — Business endpoints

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

from routers.schedules import _serialize_schedule

router = APIRouter(tags=['Business'])

# ==================== PUBLIC BUSINESS PAGE ====================

@router.get("/api/business/{slug}")
async def get_business_page(
    slug: str,
    db: AsyncSession = Depends(get_db)
):
    """Public business page — no auth required. Returns business profile + schedules."""
    result = await db.execute(select(User).where(User.business_slug == slug))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Business not found")
    
    # Base profile
    profile = {
        "id": user.id,
        "business_name": user.business_name,
        "business_type": user.business_type,
        "business_description": user.business_description,
        "business_address": user.business_address,
        "business_city": user.business_city,
        "business_state": user.business_state,
        "business_logo_url": user.business_logo_url,
        "business_website": user.business_website,
        "business_slug": user.business_slug,
        "active_role": user.active_role,
        "trust_tier": user.trust_tier,
        "rating": user.rating,
        "total_ratings": user.total_ratings,
        "kyc_verified": user.kyc_verified,
        "verification_status": user.verification_status,
        "member_since": user.created_at.isoformat() if user.created_at else None,
        "offers_transportation": user.offers_transportation,
        "offers_warehousing": user.offers_warehousing,
        # Enriched fields (Phase 2)
        "industry_vertical": user.industry_vertical,
        "employee_count": user.employee_count,
        "certifications": user.certifications or [],
        "operating_hours": user.operating_hours,
        "service_level_expectation": user.service_level_expectation,
        "phone": user.phone,
    }
    
    # Active schedules (anyone offering transport may run them — not tied to active_role)
    from routers.schedules import next_departure
    schedules = []
    sched_result = await db.execute(
        select(DeliverySchedule)
        .where(and_(DeliverySchedule.provider_id == user.id, DeliverySchedule.is_active == True))
        .order_by(DeliverySchedule.created_at.desc())
        .limit(20)
    )
    for s in sched_result.scalars().all():
        nxt = next_departure(s)
        if nxt is None:
            continue   # past one-time trip
        data = _serialize_schedule(s, user)
        data["next_departure"] = nxt.isoformat()
        schedules.append(data)
    
    # Count completed orders
    completed_result = await db.execute(
        select(func.count(Order.id)).where(and_(
            or_(Order.assigned_driver_id == user.id, Order.merchant_id == user.id),
            Order.status == "delivered"
        ))
    )
    completed_count = completed_result.scalar() or 0
    
    # Assets summary (types and count)
    assets_result = await db.execute(
        select(Asset.asset_type, func.count(Asset.id))
        .where(Asset.owner_id == user.id)
        .group_by(Asset.asset_type)
    )
    assets_summary = {row[0]: row[1] for row in assets_result.all()}
    
    # Coverage across the business's active carrier listings
    coverage, states = [], set()
    partner_result = await db.execute(
        select(LogisticsPartner).where(and_(
            LogisticsPartner.user_id == user.id, LogisticsPartner.is_active == True
        ))
    )
    for partner in partner_result.scalars().all():
        coverage.extend(partner.coverage_zones or [])
        states.update(partner.coverage_states or [])
    
    profile["schedules"] = schedules
    profile["completed_orders"] = completed_count
    profile["assets_summary"] = assets_summary
    profile["coverage_zones"] = coverage
    profile["coverage_states"] = sorted(states)
    
    return profile


@router.post("/api/business/{slug}/request-partnership")
async def request_partnership(
    slug: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Request a partnership with a business (creates PartnerConnection)."""
    # Find the target business
    target_result = await db.execute(select(User).where(User.business_slug == slug))
    target = target_result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Business not found")
    
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="Cannot partner with yourself")
    
    # Find the target's logistics partner profile (first active listing)
    lp_result = await db.execute(
        select(LogisticsPartner)
        .where(and_(LogisticsPartner.user_id == target.id, LogisticsPartner.is_active == True))
        .order_by(LogisticsPartner.created_at)
        .limit(1)
    )
    partner = lp_result.scalar_one_or_none()
    if not partner:
        raise HTTPException(status_code=400, detail="This business is not a registered logistics partner")
    
    # Check if connection already exists
    existing = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.business_id == user.id,
            PartnerConnection.partner_id == partner.id
        ))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Partnership already exists or pending")
    
    # Create connection request
    connection = PartnerConnection(
        business_id=user.id,
        partner_id=partner.id,
        status="pending",
    )
    db.add(connection)
    await db.commit()
    
    return {"message": "Partnership request sent", "partner_name": target.business_name}


