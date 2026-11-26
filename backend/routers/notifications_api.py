# /app/backend/routers/notifications_api.py
# Auto-extracted from server.py — Push Notifications endpoints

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


router = APIRouter(tags=['Push Notifications'])

# ==================== PUSH NOTIFICATION ENDPOINTS ====================

@router.get("/api/push/config")
async def get_push_config():
    return {
        "vapid_public_key": VAPID_PUBLIC_KEY,
        "enabled": bool(VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY)
    }

@router.post("/api/push/subscribe")
async def subscribe_push(
    data: PushSubscribeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    subscription = PushSubscription(
        user_id=user.id,
        endpoint=data.subscription.get("endpoint"),
        keys=data.subscription.get("keys"),
        subscription=data.subscription
    )
    
    # Upsert
    existing = await db.execute(
        select(PushSubscription).where(
            PushSubscription.endpoint == data.subscription.get("endpoint")
        )
    )
    if existing.scalar_one_or_none():
        await db.execute(
            update(PushSubscription)
            .where(PushSubscription.endpoint == data.subscription.get("endpoint"))
            .values(user_id=user.id, subscription=data.subscription)
        )
    else:
        db.add(subscription)
    
    await db.commit()
    
    return {"success": True, "message": "Subscribed to push notifications"}

@router.post("/api/push/unsubscribe")
async def unsubscribe_push(
    data: PushUnsubscribeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    await db.execute(
        delete(PushSubscription).where(and_(
            PushSubscription.endpoint == data.endpoint,
            PushSubscription.user_id == user.id
        ))
    )
    await db.commit()
    
    return {"success": True, "message": "Unsubscribed from push notifications"}

class RegisterDeviceRequest(BaseModel):
    token: str
    platform: str = "unknown"


@router.post("/api/push/register-device")
async def register_mobile_device(
    body: Optional[RegisterDeviceRequest] = None,
    token: Optional[str] = Query(None),
    platform: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Register mobile device for push notifications.

    Accepts a JSON body {token, platform} (mobile app) or legacy query params.
    """
    if body is not None:
        token, platform = body.token, body.platform
    if not token:
        raise HTTPException(status_code=422, detail="token is required")
    platform = (platform or "unknown")[:20]
    
    device = MobileDevice(
        user_id=user.id,
        token=token,
        platform=platform
    )
    
    # Upsert
    existing = await db.execute(
        select(MobileDevice).where(MobileDevice.token == token)
    )
    if existing.scalar_one_or_none():
        await db.execute(
            update(MobileDevice).where(MobileDevice.token == token)
            .values(user_id=user.id, platform=platform)
        )
    else:
        db.add(device)
    
    await db.commit()
    
    return {"success": True, "message": "Device registered"}


