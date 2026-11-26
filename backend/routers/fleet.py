# /app/backend/routers/fleet.py
# Auto-extracted from server.py — Fleet endpoints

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
import secrets

router = APIRouter(tags=['Fleet'])

# ==================== MANAGED DRIVER INVITATION ====================


@router.post("/api/fleet/invite-driver")
async def invite_managed_driver(
    body: InviteDriverRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Provider invites a driver to join their fleet.
    Creates a stub user with invitation token, sends email with fleet ID + login link.
    """
    if user.active_role not in ("provider", "logistics"):
        raise HTTPException(status_code=403, detail="Only logistics providers can invite drivers")
    
    # Check if email already exists
    existing = await db.execute(select(User).where(User.email == body.email))
    existing_user = existing.scalar_one_or_none()
    
    if existing_user:
        if existing_user.invited_by_provider_id == user.id:
            raise HTTPException(status_code=400, detail="Driver already invited to your fleet")
        raise HTTPException(status_code=400, detail="Email already registered on StrapQ")
    
    # Count existing fleet drivers to generate fleet_id
    fleet_result = await db.execute(
        select(User).where(User.invited_by_provider_id == user.id)
    )
    fleet_count = len(fleet_result.scalars().all())
    fleet_id = f"DRV-{fleet_count + 1:03d}"
    
    # Generate invitation token
    invitation_token = secrets.token_urlsafe(32)
    
    # Create stub user
    stub_driver = User(
        email=body.email,
        password_hash=hash_password(secrets.token_urlsafe(16)),  # Temporary password
        full_name=body.full_name,
        phone=body.phone or "",  # Driver can update it when accepting the invite
        roles=["driver"],
        active_role="driver",
        intended_role="driver",
        driver_type="managed",
        company_id=user.id,
        invited_by_provider_id=user.id,
        fleet_id=fleet_id,
        invitation_token=invitation_token,
        invitation_accepted=False,
        verification_status="pending",
        wallet_type="standard",  # Uses provider's master wallet
    )
    db.add(stub_driver)
    await db.commit()
    await db.refresh(stub_driver)
    
    # TODO: Send email via email service with invitation link
    # For now, return the token for testing
    return {
        "message": f"Invitation sent to {body.email}",
        "driver_id": stub_driver.id,
        "fleet_id": fleet_id,
        "invitation_token": invitation_token,
        "invitation_link": f"/join-fleet?token={invitation_token}"
    }


@router.post("/api/fleet/accept-invitation")
async def accept_fleet_invitation(
    body: AcceptInvitationRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Managed driver accepts fleet invitation — sets their password and phone,
    then they can upload NIN + selfie for verification.
    """
    result = await db.execute(
        select(User).where(User.invitation_token == body.invitation_token)
    )
    driver = result.scalar_one_or_none()
    
    if not driver:
        raise HTTPException(status_code=404, detail="Invalid invitation token")
    if (body.email or "").strip().lower() != (driver.email or "").lower():
        raise HTTPException(status_code=400, detail="Use the email address this invite was sent to")
    
    if driver.invitation_accepted:
        raise HTTPException(status_code=400, detail="Invitation already accepted")
    
    # Complete registration
    driver.password_hash = hash_password(body.password)
    driver.phone = body.phone or driver.phone or ""
    driver.invitation_accepted = True
    driver.invitation_token = None  # Consume token
    
    await db.commit()
    
    token = create_access_token({"sub": driver.id})
    
    return {
        "message": f"Welcome to the fleet! Your fleet ID is {driver.fleet_id}",
        "access_token": token,
        "token_type": "bearer",
        "fleet_id": driver.fleet_id,
        "provider_id": driver.invited_by_provider_id,
        "next_step": "Upload NIN document and selfie for verification"
    }


@router.get("/api/fleet/drivers")
async def get_fleet_drivers(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all drivers in a provider's fleet."""
    if user.active_role not in ("provider", "logistics"):
        raise HTTPException(status_code=403, detail="Only logistics providers can view fleet")
    
    result = await db.execute(
        select(User).where(or_(
            User.invited_by_provider_id == user.id,
            User.company_id == user.id,
        ))
    )
    drivers = result.scalars().all()

    # Accepted, unfinished orders per driver (multi-order view)
    active = {}
    if drivers:
        rows = await db.execute(
            select(Order.assigned_driver_id, func.count())
            .where(and_(
                Order.assigned_driver_id.in_([d.id for d in drivers]),
                Order.job_accepted_at.isnot(None),
                Order.status.notin_(("delivered", "cancelled", "completed")),
            ))
            .group_by(Order.assigned_driver_id)
        )
        active = dict(rows.all())

    return {"drivers": [{
        "id": d.id,
        "fleet_id": d.fleet_id,
        "full_name": d.full_name,
        "email": d.email,
        "phone": d.phone,
        "invitation_accepted": d.invitation_accepted,
        "verification_status": d.verification_status,
        "rating": d.rating,
        "driver_status": d.driver_status or "offline",
        "current_city": d.current_city,
        "total_trips": d.total_trips or 0,
        "active_orders": active.get(d.id, 0),
        "max_active_orders": int(d.max_active_orders or 1),
        "created_at": d.created_at.isoformat() if d.created_at else None,
    } for d in drivers]}


