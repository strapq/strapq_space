# /app/backend/routers/analytics.py
# Auto-extracted from server.py — Analytics endpoints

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


router = APIRouter(tags=['Analytics'])

# ==================== ANALYTICS ENDPOINTS ====================

@router.get("/api/analytics/overview")
async def get_analytics_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get analytics overview for dashboard"""
    
    # Get date ranges
    now = datetime.now(timezone.utc)
    thirty_days_ago = now - timedelta(days=30)
    seven_days_ago = now - timedelta(days=7)
    
    # Base query for user's orders
    if "merchant" in (user.roles or []):
        base_filter = Order.merchant_id == user.id
    else:
        # For providers, get orders assigned to their assets
        assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
        asset_ids = [a[0] for a in assets_result.fetchall()]
        if asset_ids:
            base_filter = or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids])
        else:
            base_filter = Order.assigned_driver_id == user.id
    
    # Total orders
    total_result = await db.execute(select(func.count()).select_from(Order).where(base_filter))
    total_orders = total_result.scalar() or 0
    
    # Orders this month
    month_result = await db.execute(
        select(func.count()).select_from(Order).where(and_(
            base_filter,
            Order.created_at >= thirty_days_ago
        ))
    )
    orders_this_month = month_result.scalar() or 0
    
    # Completed orders
    completed_result = await db.execute(
        select(func.count()).select_from(Order).where(and_(
            base_filter,
            Order.status == "delivered"
        ))
    )
    completed_orders = completed_result.scalar() or 0
    
    # Total revenue/spending
    revenue_result = await db.execute(
        select(func.sum(Order.total_price)).where(and_(
            base_filter,
            Order.status == "delivered"
        ))
    )
    total_revenue = revenue_result.scalar() or 0
    
    # Revenue this month
    month_revenue_result = await db.execute(
        select(func.sum(Order.total_price)).where(and_(
            base_filter,
            Order.status == "delivered",
            Order.created_at >= thirty_days_ago
        ))
    )
    revenue_this_month = month_revenue_result.scalar() or 0
    
    # Average rating
    rating_result = await db.execute(
        select(func.avg(Order.driver_rating)).where(and_(
            base_filter,
            Order.driver_rating != None
        ))
    )
    avg_rating = rating_result.scalar()
    
    # Orders by status
    status_counts = {}
    for status in ["pending", "matched", "in_transit", "delivered", "cancelled"]:
        count_result = await db.execute(
            select(func.count()).select_from(Order).where(and_(
                base_filter,
                Order.status == status
            ))
        )
        status_counts[status] = count_result.scalar() or 0
    
    # Success rate
    success_rate = (completed_orders / total_orders * 100) if total_orders > 0 else 0
    
    return {
        "total_orders": total_orders,
        "orders_this_month": orders_this_month,
        "completed_orders": completed_orders,
        "total_revenue": float(total_revenue),
        "revenue_this_month": float(revenue_this_month),
        "average_rating": round(avg_rating, 2) if avg_rating else None,
        "success_rate": round(success_rate, 1),
        "status_breakdown": status_counts
    }


@router.get("/api/analytics/trends")
async def get_analytics_trends(
    days: int = Query(default=30, le=90),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get order and revenue trends over time"""
    
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=days)
    
    # Base filter
    if "merchant" in (user.roles or []):
        base_filter = Order.merchant_id == user.id
    else:
        assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
        asset_ids = [a[0] for a in assets_result.fetchall()]
        if asset_ids:
            base_filter = or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids])
        else:
            base_filter = Order.assigned_driver_id == user.id
    
    # Get orders in date range
    orders_result = await db.execute(
        select(Order).where(and_(
            base_filter,
            Order.created_at >= start_date
        )).order_by(Order.created_at)
    )
    orders = orders_result.scalars().all()
    
    # Group by date
    trends = {}
    for order in orders:
        date_key = order.created_at.strftime("%Y-%m-%d") if order.created_at else "unknown"
        if date_key not in trends:
            trends[date_key] = {"date": date_key, "orders": 0, "revenue": 0, "completed": 0}
        trends[date_key]["orders"] += 1
        if order.status == "delivered":
            trends[date_key]["revenue"] += float(order.total_price or 0)
            trends[date_key]["completed"] += 1
    
    # Fill in missing dates
    result = []
    current = start_date
    while current <= now:
        date_key = current.strftime("%Y-%m-%d")
        if date_key in trends:
            result.append(trends[date_key])
        else:
            result.append({"date": date_key, "orders": 0, "revenue": 0, "completed": 0})
        current += timedelta(days=1)
    
    return {"trends": result}


@router.get("/api/analytics/top-routes")
async def get_top_routes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get top performing routes"""
    
    if "merchant" in (user.roles or []):
        base_filter = Order.merchant_id == user.id
    else:
        assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
        asset_ids = [a[0] for a in assets_result.fetchall()]
        if asset_ids:
            base_filter = or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids])
        else:
            base_filter = Order.assigned_driver_id == user.id
    
    # Get completed orders
    orders_result = await db.execute(
        select(Order).where(and_(
            base_filter,
            Order.status == "delivered",
            Order.pickup_city != None,
            Order.delivery_city != None
        ))
    )
    orders = orders_result.scalars().all()
    
    # Count routes
    routes = {}
    for order in orders:
        route_key = f"{order.pickup_city} → {order.delivery_city}"
        if route_key not in routes:
            routes[route_key] = {"route": route_key, "count": 0, "revenue": 0}
        routes[route_key]["count"] += 1
        routes[route_key]["revenue"] += float(order.total_price or 0)
    
    # Sort by count
    sorted_routes = sorted(routes.values(), key=lambda x: x["count"], reverse=True)[:10]
    
    return {"top_routes": sorted_routes}


