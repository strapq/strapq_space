# /app/backend/routers/qr.py
# Auto-extracted from server.py — QR Handshake endpoints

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
import hashlib

router = APIRouter(tags=['QR Handshake'])

# ==================== QR HANDSHAKE ENDPOINTS ====================

def generate_qr_code(order_id: str, code_type: str) -> str:
    """Generate a unique QR verification code"""
    # Create a unique hash based on order_id, type, and a secret
    secret = "strapq_qr_secret_2024"
    raw = f"{order_id}:{code_type}:{secret}"
    hash_obj = hashlib.sha256(raw.encode())
    return hash_obj.hexdigest()[:8].upper()  # 8 character code


@router.get("/api/orders/{order_id}/qr-codes")
async def get_qr_codes(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get QR codes for pickup and delivery verification"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify user has access
    is_merchant = order.merchant_id == user.id
    is_driver = order.assigned_driver_id == user.id
    
    # Check if user's assets are assigned
    assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
    user_asset_ids = [a[0] for a in assets_result.fetchall()]
    is_asset_owner = any(aid in (order.assigned_assets or []) for aid in user_asset_ids)
    
    if not (is_merchant or is_driver or is_asset_owner):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    pickup_code = generate_qr_code(order_id, "pickup")
    delivery_code = generate_qr_code(order_id, "delivery")
    
    return {
        "order_id": order_id,
        "tracking_code": order.tracking_code,
        "pickup": {
            "code": pickup_code,
            "verified": order.pickup_verified if hasattr(order, 'pickup_verified') else False,
            "verified_at": order.pickup_verified_at.isoformat() if hasattr(order, 'pickup_verified_at') and order.pickup_verified_at else None
        },
        "delivery": {
            "code": delivery_code,
            "verified": order.delivery_verified if hasattr(order, 'delivery_verified') else False,
            "verified_at": order.delivery_verified_at.isoformat() if hasattr(order, 'delivery_verified_at') and order.delivery_verified_at else None
        }
    }


class QRVerifyRequest(BaseModel):
    code: str
    code_type: str  # "pickup" or "delivery"

@router.post("/api/orders/{order_id}/verify-qr")
async def verify_qr_code(
    order_id: str,
    verify_data: QRVerifyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Verify QR code for pickup or delivery"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Generate expected code
    expected_code = generate_qr_code(order_id, verify_data.code_type)
    
    if verify_data.code.upper() != expected_code:
        raise HTTPException(status_code=400, detail="Invalid verification code")
    
    now = datetime.now(timezone.utc)
    
    if verify_data.code_type == "pickup":
        # Update pickup verification
        await db.execute(
            update(Order).where(Order.id == order_id).values(
                pickup_verified=True,
                pickup_verified_at=now,
                status="in_transit" if order.status == "matched" else order.status
            )
        )
        message = "Pickup verified successfully"
        
        # Notify merchant
        await notify_user(order.merchant_id, "Pickup Confirmed!",
            f"Your package {order.tracking_code} has been picked up.",
            f"/track/{order.tracking_code}", db)
        
    elif verify_data.code_type == "delivery":
        # Update delivery verification
        await db.execute(
            update(Order).where(Order.id == order_id).values(
                delivery_verified=True,
                delivery_verified_at=now,
                status="delivered"
            )
        )
        message = "Delivery verified successfully"
        
        # Notify merchant
        await notify_user(order.merchant_id, "Delivery Confirmed!",
            f"Your package {order.tracking_code} has been delivered.",
            f"/track/{order.tracking_code}", db)
        
        # Deduct StrapQ commission from driver/provider wallet
        await db.commit()
        await db.refresh(order)
        await deduct_commission(order, db)
    else:
        raise HTTPException(status_code=400, detail="Invalid code type")
    
    await db.commit()
    
    return {
        "success": True,
        "message": message,
        "code_type": verify_data.code_type,
        "verified_at": now.isoformat()
    }


