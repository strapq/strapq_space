# /app/backend/routers/users.py
# Auto-extracted from server.py — Users endpoints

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

import uuid

router = APIRouter(tags=['Users'])

# ==================== USER PROFILE ENDPOINTS ====================


@router.put("/api/user/profile")
async def update_user_profile(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update user profile — name, phone, WhatsApp number, notification preferences."""
    updates = {}
    
    from services.shipment_service import _account_by_phone, _phone_key
    if body.full_name is not None and body.full_name.strip():
        updates["full_name"] = body.full_name.strip()
    if body.phone is not None and body.phone.strip() != (user.phone or ""):
        phone = " ".join(body.phone.split())
        if not _phone_key(phone):
            raise HTTPException(status_code=422, detail="Enter a valid phone number (e.g. 0803 123 4567)")
        other = await _account_by_phone(db, phone)
        if other and other != user.id:
            raise HTTPException(status_code=400, detail="That phone number is already used by another strapQ account")
        if not user.email and _phone_key(phone) != _phone_key(user.phone):
            raise HTTPException(status_code=400, detail="Add an email first — your phone number is how you log in")
        updates["phone"] = phone
    if body.email and not user.email:
        email = str(body.email).strip().lower()
        taken = (await db.execute(select(User.id).where(func.lower(User.email) == email))).scalars().first()
        if taken and taken != user.id:
            raise HTTPException(status_code=400, detail="That email is already registered")
        updates["email"] = email
    if body.whatsapp_number is not None:
        updates["whatsapp_number"] = body.whatsapp_number
    if body.business_name is not None and body.business_name.strip():
        updates["business_name"] = body.business_name.strip()
        # Auto-update slug when business name changes
        base_slug = generate_slug(body.business_name)
        slug_check = await db.execute(select(User).where(and_(User.business_slug == base_slug, User.id != user.id)))
        if slug_check.scalar_one_or_none():
            updates["business_slug"] = f"{base_slug}-{uuid.uuid4().hex[:6]}"
        else:
            updates["business_slug"] = base_slug
    if body.notification_preference is not None:
        valid = {"push", "email", "whatsapp", "push_and_email", "push_and_whatsapp"}
        if body.notification_preference not in valid:
            raise HTTPException(status_code=400, detail=f"Invalid preference. Must be one of: {', '.join(valid)}")
        updates["notification_preference"] = body.notification_preference
    # Business info fields
    if body.business_type is not None:
        updates["business_type"] = body.business_type
    if body.business_address is not None:
        updates["business_address"] = body.business_address
    if body.business_city is not None:
        updates["business_city"] = body.business_city
    if body.business_state is not None:
        updates["business_state"] = body.business_state
    if body.business_description is not None:
        updates["business_description"] = body.business_description
    if body.business_website is not None:
        updates["business_website"] = body.business_website
    # Enhanced business profile
    if body.employee_count is not None:
        valid_ranges = {"1", "2-10", "11-50", "51-100", "101-500", "500+"}
        if body.employee_count not in valid_ranges:
            raise HTTPException(status_code=400, detail=f"Invalid employee_count. Must be one of: {', '.join(sorted(valid_ranges))}")
        updates["employee_count"] = body.employee_count
    if body.annual_shipment_volume is not None:
        updates["annual_shipment_volume"] = body.annual_shipment_volume
    if body.average_order_weight_kg is not None:
        updates["average_order_weight_kg"] = body.average_order_weight_kg
    if body.industry_vertical is not None:
        updates["industry_vertical"] = body.industry_vertical
    if body.certifications is not None:
        updates["certifications"] = body.certifications
    if body.operating_hours is not None:
        updates["operating_hours"] = body.operating_hours
    if body.service_level_expectation is not None:
        valid_sle = {"same_day", "next_day", "scheduled", "flexible"}
        if body.service_level_expectation not in valid_sle:
            raise HTTPException(status_code=400, detail=f"Invalid service_level_expectation. Must be one of: {', '.join(sorted(valid_sle))}")
        updates["service_level_expectation"] = body.service_level_expectation
    # Provider service types
    if body.offers_transportation is not None:
        updates["offers_transportation"] = body.offers_transportation
    if body.offers_warehousing is not None:
        updates["offers_warehousing"] = body.offers_warehousing
    
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    
    await db.execute(
        update(User).where(User.id == user.id).values(**updates)
    )
    await db.commit()
    
    # Refresh user data
    result = await db.execute(select(User).where(User.id == user.id))
    updated_user = result.scalar_one()
    
    return {
        "id": updated_user.id,
        "email": updated_user.email,
        "full_name": updated_user.full_name,
        "phone": updated_user.phone,
        "whatsapp_number": updated_user.whatsapp_number,
        "business_name": updated_user.business_name,
        "notification_preference": updated_user.notification_preference,
        "roles": updated_user.roles,
        "active_role": updated_user.active_role,
        "trust_tier": updated_user.trust_tier,
        "verification_status": updated_user.verification_status,
        "wallet_balance": updated_user.wallet_balance,
        "message": "Profile updated successfully"
    }


@router.put("/api/user/password")
async def change_password(
    body: PasswordChangeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Change user password — requires current password."""
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters")
    if "admin" in (user.roles or []):
        import re as _re
        if len(body.new_password) < 10 or not _re.search(r"[A-Za-z]", body.new_password) \
                or not _re.search(r"\d", body.new_password):
            raise HTTPException(status_code=400, detail="Admin passwords need at least 10 characters, mixing letters and numbers")
        from services.audit import record
        record(db, user, "admin.change_password", target_type="user", target_id=user.id,
               summary=f"{user.email} changed their password")
    
    new_hash = hash_password(body.new_password)
    await db.execute(
        update(User).where(User.id == user.id).values(password_hash=new_hash)
    )
    await db.commit()
    
    return {"message": "Password changed successfully"}


@router.get("/api/user/notification-channel")
async def get_notification_channel(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get user's notification channel info.
    Determines whether user gets email (registered provider) or WhatsApp deep-links.
    """
    from notifications import VEHICLE_ASSET_TYPES
    
    # Check if user is a registered provider (has vehicle assets)
    is_registered_provider = False
    if user.active_role in ("provider", "logistics"):
        result = await db.execute(
            select(Asset.asset_type).where(
                and_(Asset.owner_id == user.id, Asset.asset_type.in_(VEHICLE_ASSET_TYPES))
            ).limit(1)
        )
        is_registered_provider = result.scalar_one_or_none() is not None
    
    # #toggle: WhatsApp is only offered once WhatsApp notifications work (config.WHATSAPP_ENABLED)
    from config import WHATSAPP_ENABLED
    if is_registered_provider:
        primary, channels = "email", ["push", "email"]
    elif WHATSAPP_ENABLED:
        primary, channels = "whatsapp", ["push", "whatsapp"]
    else:
        primary, channels = "push", ["push"]
    return {
        "is_registered_provider": is_registered_provider,
        "whatsapp_enabled": WHATSAPP_ENABLED,
        "notification_preference": user.notification_preference or "push_and_whatsapp",
        "email": user.email,
        "phone": user.phone,
        "whatsapp_number": user.whatsapp_number,
        "primary_channel": primary,
        "available_channels": channels,
    }


