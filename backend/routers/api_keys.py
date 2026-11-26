import hashlib
# /app/backend/routers/api_keys.py
# Auto-extracted from server.py — API Keys endpoints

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
from dependencies import Actor, as_actor, require_permission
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


router = APIRouter(tags=['API Keys'])

# ==================== API KEY MANAGEMENT ====================

@router.get("/api/api-keys")
async def get_api_keys(
    actor: Actor = Depends(require_permission("api_keys:manage")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    result = await db.execute(select(APIKey).where(APIKey.user_id == user.id))
    keys = result.scalars().all()
    
    return [{
        "id": k.id,
        "name": k.name,
        "platform": k.platform,
        "key": k.key,
        "is_active": k.is_active,
        "trusted_partners_only": k.trusted_partners_only,
        "routing_priority": k.routing_priority,
        "delivery_cost_bearer": k.delivery_cost_bearer,
        "created_at": k.created_at.isoformat() if k.created_at else None
    } for k in keys]

@router.post("/api/api-keys")
async def create_api_key(
    key_data: APIKeyCreate,
    actor: Actor = Depends(require_permission("api_keys:manage")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    raw_key = generate_api_key_value()
    api_key = APIKey(
        user_id=user.id,
        name=key_data.name,
        platform=key_data.platform,
        key=raw_key,
        key_hash=hashlib.sha256(raw_key.encode()).hexdigest(),   # /v1 looks keys up by hash
        trusted_partners_only=key_data.trusted_partners_only,
        routing_priority=key_data.routing_priority,
        delivery_cost_bearer=key_data.delivery_cost_bearer
    )
    
    db.add(api_key)
    await db.commit()
    await db.refresh(api_key)
    
    return {"id": api_key.id, "key": api_key.key, "message": "API key created"}

@router.delete("/api/api-keys/{key_id}")
async def delete_api_key(
    key_id: str,
    actor: Actor = Depends(require_permission("api_keys:manage")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    result = await db.execute(
        select(APIKey).where(and_(APIKey.id == key_id, APIKey.user_id == user.id))
    )
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    await db.execute(delete(APIKey).where(APIKey.id == key_id))
    await db.commit()
    
    return {"message": "API key deleted"}


