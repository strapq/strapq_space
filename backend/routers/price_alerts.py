# /app/backend/routers/price_alerts.py
# Auto-extracted from server.py — Price Alerts endpoints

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


router = APIRouter(tags=['Price Alerts'])

# ==================== PRICE ALERTS ====================


class PriceAlertResponse(BaseModel):
    id: str
    city: Optional[str]
    state: Optional[str]
    storage_category: str
    perishable_type: str
    max_price_per_slot: float
    is_active: bool
    notification_method: str
    trigger_count: int
    created_at: str

# Import PriceAlert model
from models import PriceAlert

@router.get("/api/price-alerts")
async def get_price_alerts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all price alerts for the current user"""
    result = await db.execute(
        select(PriceAlert).where(PriceAlert.user_id == user.id).order_by(PriceAlert.created_at.desc())
    )
    alerts = result.scalars().all()
    
    return [{
        "id": a.id,
        "city": a.city,
        "state": a.state,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "max_price_per_slot": a.max_price_per_slot,
        "is_active": a.is_active,
        "notification_method": a.notification_method,
        "trigger_count": a.trigger_count,
        "last_triggered": a.last_triggered.isoformat() if a.last_triggered else None,
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in alerts]

@router.post("/api/price-alerts")
async def create_price_alert(
    alert_data: PriceAlertCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new price alert"""
    
    # Check for duplicate alerts
    existing = await db.execute(
        select(PriceAlert).where(and_(
            PriceAlert.user_id == user.id,
            PriceAlert.city == alert_data.city,
            PriceAlert.storage_category == alert_data.storage_category,
            PriceAlert.perishable_type == alert_data.perishable_type,
            PriceAlert.is_active == True
        ))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Similar alert already exists")
    
    alert = PriceAlert(
        user_id=user.id,
        city=alert_data.city,
        state=alert_data.state,
        storage_category=alert_data.storage_category,
        perishable_type=alert_data.perishable_type,
        max_price_per_slot=alert_data.max_price_per_slot,
        notification_method=alert_data.notification_method
    )
    
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    
    return {
        "id": alert.id,
        "message": "Price alert created successfully",
        "alert": {
            "city": alert.city,
            "storage_category": alert.storage_category,
            "max_price_per_slot": alert.max_price_per_slot
        }
    }

@router.delete("/api/price-alerts/{alert_id}")
async def delete_price_alert(
    alert_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a price alert"""
    result = await db.execute(
        select(PriceAlert).where(and_(PriceAlert.id == alert_id, PriceAlert.user_id == user.id))
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await db.execute(delete(PriceAlert).where(PriceAlert.id == alert_id))
    await db.commit()
    
    return {"message": "Alert deleted"}

@router.put("/api/price-alerts/{alert_id}/toggle")
async def toggle_price_alert(
    alert_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Toggle a price alert on/off"""
    result = await db.execute(
        select(PriceAlert).where(and_(PriceAlert.id == alert_id, PriceAlert.user_id == user.id))
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    new_status = not alert.is_active
    await db.execute(
        update(PriceAlert).where(PriceAlert.id == alert_id).values(is_active=new_status)
    )
    await db.commit()
    
    return {"message": f"Alert {'activated' if new_status else 'deactivated'}", "is_active": new_status}

@router.post("/api/price-alerts/check")
async def check_price_alerts(db: AsyncSession = Depends(get_db)):
    """Check all active alerts and notify users of matching storage deals"""
    
    # Get all active alerts
    alerts_result = await db.execute(
        select(PriceAlert).where(PriceAlert.is_active == True)
    )
    alerts = alerts_result.scalars().all()
    
    triggered_count = 0
    
    for alert in alerts:
        # Find matching storage assets below the price threshold
        query = select(Asset).where(
            and_(
                Asset.asset_type.in_(["warehouse", "dark_store", "cold_storage"]),
                Asset.status == "available",
                Asset.storage_category == alert.storage_category,
                Asset.perishable_type == alert.perishable_type,
                Asset.price_per_slot <= alert.max_price_per_slot,
                Asset.available_slots > 0
            )
        )
        
        if alert.city:
            query = query.where(Asset.city == alert.city)
        if alert.state:
            query = query.where(Asset.state == alert.state)
        
        result = await db.execute(query.limit(3))
        matching_assets = result.scalars().all()
        
        if matching_assets:
            # Notify the user
            best_deal = matching_assets[0]
            await notify_user(
                alert.user_id,
                "Price Alert: Storage Deal Found!",
                f"{best_deal.name} in {best_deal.city} is now ₦{best_deal.price_per_slot}/slot (your target: ₦{alert.max_price_per_slot})",
                "/orders/new",
                db
            )
            
            # Update alert stats
            await db.execute(
                update(PriceAlert).where(PriceAlert.id == alert.id)
                .values(
                    last_triggered=datetime.now(timezone.utc),
                    trigger_count=alert.trigger_count + 1
                )
            )
            triggered_count += 1
    
    await db.commit()
    
    return {"checked": len(alerts), "triggered": triggered_count}


