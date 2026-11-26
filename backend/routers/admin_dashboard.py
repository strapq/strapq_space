# /app/backend/routers/admin_dashboard.py
# Auto-extracted from server.py — Admin Dashboard endpoints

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


router = APIRouter(tags=['Admin Dashboard'])

# ==================== ADMIN DASHBOARD ENDPOINTS ====================

@router.get("/api/admin/overview")
async def admin_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin dashboard overview — key metrics at a glance."""
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    from sqlalchemy import func
    
    # User counts by role
    total_users = (await db.execute(select(func.count(User.id)))).scalar() or 0
    
    # Verification queue
    pending_verifications = (await db.execute(
        select(func.count(User.id)).where(User.verification_status == "under_review")
    )).scalar() or 0
    
    # Order stats
    total_orders = (await db.execute(select(func.count(Order.id)))).scalar() or 0
    active_orders = (await db.execute(
        select(func.count(Order.id)).where(Order.status.in_(["pending", "matched", "in_transit"]))
    )).scalar() or 0
    
    # Revenue (total commissions collected)
    total_commissions = (await db.execute(
        select(func.sum(Order.commission_amount)).where(Order.commission_deducted == True)
    )).scalar() or 0
    
    # Settlement stats
    overdue_settlements = (await db.execute(
        select(func.count(Order.id)).where(Order.settlement_status == "overdue")
    )).scalar() or 0
    
    # Debt overview
    total_debt = (await db.execute(
        select(func.sum(User.current_debt)).where(User.current_debt > 0)
    )).scalar() or 0
    debt_blocked_users = (await db.execute(
        select(func.count(User.id)).where(User.debt_blocked == True)
    )).scalar() or 0

    # Work queues: KYC changes requested, open support issues, storage listings awaiting review
    from models import SupportIssue, Asset
    open_issues = (await db.execute(
        select(func.count(SupportIssue.id)).where(SupportIssue.status.in_(["open", "in_progress", "waiting_on_user"]))
    )).scalar() or 0
    urgent_issues = (await db.execute(
        select(func.count(SupportIssue.id)).where(and_(
            SupportIssue.status.in_(["open", "in_progress"]), SupportIssue.priority.in_(["high", "urgent"])))
    )).scalar() or 0
    pending_listings = (await db.execute(
        select(func.count(Asset.id)).where(Asset.vetting_status == "pending_review")
    )).scalar() or 0
    
    return {
        "users": {
            "total": total_users,
            "pending_verifications": pending_verifications,
        },
        "queues": {
            "pending_verifications": pending_verifications,
            "open_issues": open_issues,
            "urgent_issues": urgent_issues,
            "pending_storage_listings": pending_listings,
        },
        "orders": {
            "total": total_orders,
            "active": active_orders,
        },
        "finance": {
            "total_commissions": total_commissions,
            "overdue_settlements": overdue_settlements,
            "total_outstanding_debt": total_debt,
            "debt_blocked_users": debt_blocked_users,
        }
    }


@router.get("/api/admin/users")
async def admin_list_users(
    role: Optional[str] = None,
    verification_status: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin: List all users with filters."""
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    query = select(User)
    
    if verification_status:
        query = query.where(User.verification_status == verification_status)
    
    query = query.order_by(User.created_at.desc()).offset((page - 1) * limit).limit(limit)
    
    result = await db.execute(query)
    users = result.scalars().all()
    
    return {"users": [{
        "id": u.id,
        "full_name": u.full_name,
        "email": u.email,
        "phone": u.phone,
        "roles": u.roles,
        "active_role": u.active_role,
        "business_name": u.business_name,
        "verification_status": u.verification_status,
        "wallet_balance": u.wallet_balance,
        "current_debt": u.current_debt,
        "debt_blocked": u.debt_blocked,
        "dva_account_number": u.dva_account_number,
        "trust_tier": u.trust_tier,
        "rating": u.rating,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    } for u in users], "page": page, "limit": limit}


@router.get("/api/admin/orders")
async def admin_list_orders(
    status_filter: Optional[str] = None,
    settlement_filter: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin: List all orders with filters."""
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    query = select(Order)
    
    if status_filter:
        query = query.where(Order.status == status_filter)
    if settlement_filter:
        query = query.where(Order.settlement_status == settlement_filter)
    
    query = query.order_by(Order.created_at.desc()).offset((page - 1) * limit).limit(limit)
    
    result = await db.execute(query)
    orders = result.scalars().all()
    
    return {"orders": [{
        "id": o.id,
        "tracking_code": o.tracking_code,
        "status": o.status,
        "order_type": o.order_type,
        "merchant_id": o.merchant_id,
        "assigned_driver_id": o.assigned_driver_id,
        "total_price": o.total_price,
        "delivery_fee": o.delivery_fee,
        "commission_amount": o.commission_amount,
        "commission_deducted": o.commission_deducted,
        "settlement_status": o.settlement_status,
        "settlement_deadline": o.settlement_deadline.isoformat() if o.settlement_deadline else None,
        "payment_method": o.payment_method,
        "payment_bearer": o.payment_bearer,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    } for o in orders], "page": page, "limit": limit}


@router.post("/api/admin/orders/{order_id}/reconcile")
async def admin_reconcile_order(
    order_id: str,
    body: ReconcileRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin: Manually reconcile an overdue settlement."""
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.settlement_status != "overdue":
        raise HTTPException(status_code=400, detail="Order is not overdue for reconciliation")
    
    order.settlement_status = "reconciled"
    order.reconciliation_notes = body.notes
    order.reconciled_amount = body.adjusted_amount
    order.reconciled_by = user.id
    order.reconciled_at = datetime.now(timezone.utc)
    from services.audit import record
    record(db, user, "order.reconcile", target_type="order", target_id=order.id,
           summary=f"{user.email} reconciled settlement for {order.tracking_code}",
           meta={"adjusted_amount": body.adjusted_amount, "notes": body.notes})

    await db.commit()
    
    return {
        "status": "reconciled",
        "order_id": order_id,
        "notes": body.notes,
        "adjusted_amount": body.adjusted_amount,
        "reconciled_at": order.reconciled_at.isoformat()
    }


