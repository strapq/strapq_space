# /app/backend/routers/recommendations.py
# Auto-extracted from server.py — Recommendations endpoints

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


router = APIRouter(tags=['Recommendations'])

# ==================== SMART RECOMMENDATIONS ====================


@router.post("/api/recommendations/storage")
async def get_storage_recommendations(
    request: RecommendationRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get smart storage recommendations based on category, type, and proximity"""
    
    # Build base query for matching storage assets
    query = select(Asset).where(
        and_(
            Asset.asset_type.in_(["warehouse", "dark_store", "cold_storage"]),
            Asset.status == "available",
            Asset.storage_category == request.storage_category,
            Asset.perishable_type == request.perishable_type,
            Asset.available_slots >= request.slots_needed
        )
    )
    
    result = await db.execute(query)
    assets = result.scalars().all()
    
    # Score and rank recommendations
    recommendations = []
    slot_ref = get_slot_reference(request.storage_category, request.perishable_type)
    
    for asset in assets:
        score = 0
        match_reasons = []
        
        # Base score for matching quadrant
        score += 50
        match_reasons.append(f"Matches {slot_ref.quadrant} requirements")
        
        # Proximity scoring
        proximity_label = "Other Region"
        if request.user_city and asset.city:
            if asset.city.lower() == request.user_city.lower():
                score += 30
                proximity_label = "Same City"
                match_reasons.append("Located in your city")
            elif request.user_state and asset.state:
                if asset.state.lower() == request.user_state.lower():
                    score += 15
                    proximity_label = "Same State"
                    match_reasons.append("Located in your state")
        
        # Capacity scoring - prefer assets with good availability
        availability_ratio = asset.available_slots / max(asset.total_slots, 1)
        if availability_ratio > 0.7:
            score += 10
            match_reasons.append("High availability")
        elif availability_ratio > 0.4:
            score += 5
        
        # Trusted partner bonus
        if asset.is_trusted:
            score += 15
            match_reasons.append("Trusted Partner")
        
        # Price competitiveness (lower is better)
        if asset.price_per_slot:
            if asset.price_per_slot < 500:
                score += 10
                match_reasons.append("Competitive pricing")
            elif asset.price_per_slot < 800:
                score += 5
        
        # Get owner info
        owner_result = await db.execute(select(User).where(User.id == asset.owner_id))
        owner = owner_result.scalar_one_or_none()
        
        # Calculate estimated price
        estimated_price = (asset.price_per_slot or 500) * request.slots_needed
        
        recommendations.append({
            "id": asset.id,
            "name": asset.name,
            "asset_type": asset.asset_type,
            "location": {
                "city": asset.city,
                "state": asset.state,
                "address": asset.address
            },
            "proximity": proximity_label,
            "available_slots": asset.available_slots,
            "total_slots": asset.total_slots,
            "price_per_slot": asset.price_per_slot or 500,
            "estimated_price": estimated_price,
            "is_trusted": asset.is_trusted,
            "owner_name": owner.business_name or owner.full_name if owner else "Unknown",
            "owner_rating": owner.rating if owner else 0,
            "match_score": min(score, 100),  # Cap at 100
            "match_reasons": match_reasons[:3],  # Top 3 reasons
            "quadrant": slot_ref.quadrant,
            "slot_reference": slot_ref.reference_text,
            "features": asset.features or []
        })
    
    # Sort by score (highest first)
    recommendations.sort(key=lambda x: -x["match_score"])
    
    # Return top 5 recommendations
    return {
        "recommendations": recommendations[:5],
        "total_found": len(recommendations),
        "quadrant": slot_ref.quadrant,
        "category": request.storage_category,
        "perishable_type": request.perishable_type,
        "reference_text": slot_ref.reference_text
    }


@router.get("/api/recommendations/transport")
async def get_transport_recommendations(
    pickup_city: str,
    pickup_state: Optional[str] = None,
    delivery_city: Optional[str] = None,
    vehicle_type: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get smart transport recommendations based on route and vehicle needs"""
    
    # Build query
    from services.vehicle_class import VEHICLE_TYPES as _VEHICLE_TYPES
    query = select(Asset).where(
        and_(
            Asset.asset_type.in_(_VEHICLE_TYPES),
            Asset.status == "available"
        )
    )
    
    if vehicle_type:
        query = query.where(Asset.asset_type == vehicle_type)
    
    # Prefer assets in pickup city
    result = await db.execute(query)
    assets = result.scalars().all()
    
    recommendations = []
    
    for asset in assets:
        score = 50  # Base score
        match_reasons = []
        
        # Proximity to pickup
        if asset.city and asset.city.lower() == pickup_city.lower():
            score += 30
            match_reasons.append("Located at pickup city")
        elif asset.state and pickup_state and asset.state.lower() == pickup_state.lower():
            score += 15
            match_reasons.append("Located in pickup state")
        
        # Trusted bonus
        if asset.is_trusted:
            score += 15
            match_reasons.append("Trusted Partner")
        
        # Get owner
        owner_result = await db.execute(select(User).where(User.id == asset.owner_id))
        owner = owner_result.scalar_one_or_none()
        
        recommendations.append({
            "id": asset.id,
            "name": asset.name,
            "asset_type": asset.asset_type,
            "location": {
                "city": asset.city,
                "state": asset.state
            },
            "price_per_km": asset.price_per_km,
            "is_trusted": asset.is_trusted,
            "owner_name": owner.business_name or owner.full_name if owner else "Unknown",
            "owner_rating": owner.rating if owner else 0,
            "match_score": min(score, 100),
            "match_reasons": match_reasons[:3],
            "features": asset.features or [],
            "wheeler_type": asset.wheeler_type
        })
    
    recommendations.sort(key=lambda x: -x["match_score"])
    
    return {
        "recommendations": recommendations[:5],
        "total_found": len(recommendations),
        "pickup_city": pickup_city
    }


