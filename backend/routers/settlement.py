# /app/backend/routers/settlement.py
# Auto-extracted from server.py — Admin Settlement endpoints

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


router = APIRouter(tags=['Admin Settlement'])

# ==================== BACKGROUND SETTLEMENT JOB ====================

@router.post("/api/admin/run-settlement-check")
async def run_settlement_check(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Admin-triggered (or cron) daily job:
    1. Auto-deduct commissions past 24hr mark
    2. Flag orders past 7-day withdrawal window
    3. Expire stale negotiations
    """
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    now = datetime.now(timezone.utc)
    results = {"commissions_deducted": 0, "settlements_flagged": 0, "negotiations_expired": 0}
    
    # 1. Find delivered orders where commission hasn't been deducted (shouldn't happen
    #    normally since we deduct on delivery, but this catches edge cases)
    undeducted = await db.execute(
        select(Order).where(
            Order.status == "delivered",
            Order.commission_deducted == False,
            Order.delivery_verified_at != None
        )
    )
    for order in undeducted.scalars().all():
        try:
            await deduct_commission(order, db)
            results["commissions_deducted"] += 1
        except Exception as e:
            logger.error(f"Failed to deduct commission for order {order.id}: {e}")
    
    # 2. Flag orders whose commission is still owed (debt) past the 7-day window
    overdue = await db.execute(
        select(Order).where(
            Order.commission_deducted == True,
            Order.settlement_status == "pending",
            Order.settlement_deadline != None,
            Order.settlement_deadline < now
        )
    )
    for order in overdue.scalars().all():
        order.settlement_status = "overdue"
        results["settlements_flagged"] += 1
    
    # 3. Expire stale negotiations (30+ min inactive)
    stale_negs = await db.execute(
        select(PriceNegotiation).where(
            PriceNegotiation.status.in_(["pending", "driver_countered", "merchant_countered"]),
            PriceNegotiation.expires_at != None,
            PriceNegotiation.expires_at < now
        )
    )
    for neg in stale_negs.scalars().all():
        neg.status = "expired"
        results["negotiations_expired"] += 1
    
    await db.commit()
    
    return {"message": "Settlement check complete", "results": results}


