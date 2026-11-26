# /app/backend/routers/dashboard.py
# Auto-extracted from server.py — Dashboard endpoints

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


router = APIRouter(tags=['Dashboard'])

# ==================== DASHBOARD STATS ====================

@router.get("/api/dashboard/stats")
async def get_dashboard_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if user.active_role in ("merchant", "basic"):
        # Sender stats (businesses and individuals)
        orders_result = await db.execute(
            select(func.count()).select_from(Order).where(Order.merchant_id == user.id)
        )
        total_orders = orders_result.scalar()
        
        active_result = await db.execute(
            select(func.count()).select_from(Order).where(and_(
                Order.merchant_id == user.id,
                Order.status.in_(["pending", "dispatched", "matched", "in_transit"])
            ))
        )
        active_orders = active_result.scalar()
        
        return {
            "total_orders": total_orders,
            "active_orders": active_orders,
            "wallet_balance": user.wallet_balance,
            "api_keys_count": 0  # Calculate if needed
        }
    else:
        # Provider stats
        assets_result = await db.execute(
            select(func.count()).select_from(Asset).where(Asset.owner_id == user.id)
        )
        total_assets = assets_result.scalar()
        
        active_result = await db.execute(
            select(func.count()).select_from(Asset).where(and_(
                Asset.owner_id == user.id,
                Asset.status == "available"
            ))
        )
        active_assets = active_result.scalar()
        
        return {
            "total_assets": total_assets,
            "active_assets": active_assets,
            "completed_jobs": 0,
            "total_earnings": 0,
            "wallet_balance": user.wallet_balance,
            "rating": user.rating,
            "trust_tier": user.trust_tier
        }


@router.get("/api/prompts")
async def get_prompts(user: User = Depends(get_current_user)):
    """Get smart prompts for the user based on their role and data"""
    prompts = []
    
    if user.active_role == "merchant":
        prompts = [
            {
                "id": "1",
                "text": "Book storage for your inventory",
                "action": "/orders/new?type=storage",
                "icon": "warehouse"
            },
            {
                "id": "2", 
                "text": "Make a delivery",
                "action": "/orders/new?type=delivery",
                "icon": "truck"
            },
            {
                "id": "3",
                "text": "Generate API keys for e-commerce integration",
                "action": "/api-keys",
                "icon": "key"
            }
        ]
    else:
        prompts = [
            {
                "id": "1",
                "text": "Add a new asset to your fleet",
                "action": "/assets",
                "icon": "plus"
            },
            {
                "id": "2",
                "text": "View your assigned jobs",
                "action": "/driver",
                "icon": "truck"
            },
            {
                "id": "3",
                "text": "Check your earnings",
                "action": "/driver",
                "icon": "dollar"
            }
        ]
    
    return {"prompts": prompts}


