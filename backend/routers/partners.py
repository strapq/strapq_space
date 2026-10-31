# /app/backend/routers/partners.py
# Auto-extracted from server.py — Partners endpoints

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


router = APIRouter(tags=['Partners'])

# ==================== LOGISTICS PARTNER ENDPOINTS ====================

@router.post("/api/logistics-partners")
async def register_logistics_partner(
    partner_data: LogisticsPartnerCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Register as a logistics partner for B2B services"""
    
    # Add logistics role
    if "logistics" not in user.roles:
        new_roles = user.roles + ["logistics"]
        await db.execute(
            update(User).where(User.id == user.id).values(roles=new_roles)
        )
    
    partner = LogisticsPartner(
        user_id=user.id,
        business_name=partner_data.business_name,
        description=partner_data.description,
        coverage_zones=[z.dict() for z in partner_data.coverage_zones],
        pricing_model=partner_data.pricing_model,
        static_rates=partner_data.static_rates or {},
        base_drop_fee=partner_data.base_drop_fee,
        price_per_km=partner_data.price_per_km,
        price_per_slot=partner_data.price_per_slot
    )
    
    db.add(partner)
    await db.commit()
    await db.refresh(partner)
    
    return {"id": partner.id, "message": "Logistics partner registered"}

@router.get("/api/logistics-partners")
async def list_logistics_partners(
    city: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """List available logistics partners"""
    result = await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.is_active == True)
    )
    partners = result.scalars().all()
    
    # Filter by city if provided
    if city:
        filtered = []
        for p in partners:
            for zone in (p.coverage_zones or []):
                if city in zone.get("origin_cities", []) or city in zone.get("destination_cities", []):
                    filtered.append(p)
                    break
        partners = filtered
    
    return [{
        "id": p.id,
        "business_name": p.business_name,
        "description": p.description,
        "is_verified": p.is_verified,
        "rating": p.rating,
        "completed_jobs": p.completed_jobs,
        "pricing_model": p.pricing_model,
        "coverage_zones": p.coverage_zones
    } for p in partners]

@router.post("/api/logistics-partners/{partner_id}/connect")
async def connect_to_partner(
    partner_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Connect to a logistics partner (business sends request)"""
    
    # Check partner exists
    partner_result = await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.id == partner_id)
    )
    partner = partner_result.scalar_one_or_none()
    if not partner:
        raise HTTPException(status_code=404, detail="Partner not found")
    
    # Check existing connection
    existing = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.business_id == user.id,
            PartnerConnection.partner_id == partner_id
        ))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Already connected")
    
    connection = PartnerConnection(
        business_id=user.id,
        partner_id=partner_id,
        status="pending"
    )
    
    db.add(connection)
    await db.commit()
    
    # Notify partner
    await notify_user(partner.user_id, "New Connection Request",
        f"{user.business_name or user.full_name} wants to connect with your logistics service",
        "/dashboard", db)
    
    return {"message": "Connection request sent"}

@router.put("/api/logistics-partners/connections/{connection_id}")
async def update_connection(
    connection_id: str,
    status: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Approve or reject a connection request"""
    
    # Get connection
    conn_result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(PartnerConnection.id == connection_id)
    )
    row = conn_result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    connection, partner = row
    
    # Check authorization
    if partner.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    await db.execute(
        update(PartnerConnection).where(PartnerConnection.id == connection_id)
        .values(status=status)
    )
    await db.commit()
    
    return {"message": f"Connection {status}"}


# ==================== CARRIER ROSTER ENDPOINTS ====================

@router.get("/api/carrier-roster")
async def get_carrier_roster(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get business's carrier roster (connected partners)"""
    
    result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(PartnerConnection.business_id == user.id)
        .order_by(PartnerConnection.priority_order)
    )
    rows = result.all()
    
    return [{
        "id": conn.id,
        "partner_id": partner.id,
        "partner_name": partner.business_name,
        "partner_description": partner.description,
        "partner_is_verified": partner.is_verified,
        "partner_rating": partner.rating,
        "partner_completed_jobs": partner.completed_jobs,
        "partner_pricing_model": partner.pricing_model,
        "status": conn.status,
        "priority_order": conn.priority_order,
        "coverage_zones": partner.coverage_zones,
        "created_at": conn.created_at.isoformat() if conn.created_at else None
    } for conn, partner in rows]


@router.delete("/api/carrier-roster/{connection_id}")
async def remove_from_roster(
    connection_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Remove a partner from carrier roster"""
    
    result = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.id == connection_id,
            PartnerConnection.business_id == user.id
        ))
    )
    connection = result.scalar_one_or_none()
    if not connection:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    await db.delete(connection)
    await db.commit()
    
    return {"message": "Partner removed from roster"}


@router.put("/api/carrier-roster/{connection_id}/priority")
async def update_roster_priority(
    connection_id: str,
    direction: str = Query(..., pattern="^(up|down)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update partner priority in roster (move up or down)"""
    
    # Get current connection
    result = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.id == connection_id,
            PartnerConnection.business_id == user.id
        ))
    )
    connection = result.scalar_one_or_none()
    if not connection:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    current_priority = connection.priority_order
    
    # Get all connections for this business ordered by priority
    all_conns = await db.execute(
        select(PartnerConnection).where(PartnerConnection.business_id == user.id)
        .order_by(PartnerConnection.priority_order)
    )
    connections_list = list(all_conns.scalars().all())
    
    # Find current index
    current_index = next((i for i, c in enumerate(connections_list) if c.id == connection_id), None)
    if current_index is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    # Swap with adjacent
    if direction == "up" and current_index > 0:
        swap_index = current_index - 1
    elif direction == "down" and current_index < len(connections_list) - 1:
        swap_index = current_index + 1
    else:
        return {"message": "Already at boundary"}
    
    # Swap priorities
    swap_conn = connections_list[swap_index]
    await db.execute(
        update(PartnerConnection).where(PartnerConnection.id == connection.id)
        .values(priority_order=swap_conn.priority_order)
    )
    await db.execute(
        update(PartnerConnection).where(PartnerConnection.id == swap_conn.id)
        .values(priority_order=current_priority)
    )
    await db.commit()
    
    return {"message": f"Priority moved {direction}"}


@router.put("/api/api-keys/{key_id}/settings")
async def update_api_key_settings(
    key_id: str,
    settings: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update routing settings for an API key"""
    
    result = await db.execute(
        select(APIKey).where(and_(APIKey.id == key_id, APIKey.user_id == user.id))
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    # Validate settings
    routing_priority = settings.get("routing_priority", api_key.routing_priority)
    delivery_cost_bearer = settings.get("delivery_cost_bearer", api_key.delivery_cost_bearer)
    trusted_only = settings.get("trusted_partners_only", bool(api_key.trusted_partners_only))
    
    if routing_priority not in ["cheapest_first", "preferred_sequence"]:
        raise HTTPException(status_code=400, detail="Invalid routing priority")
    if delivery_cost_bearer not in ["business", "customer"]:
        raise HTTPException(status_code=400, detail="Invalid delivery cost bearer")
    if not isinstance(trusted_only, bool):
        raise HTTPException(status_code=400, detail="trusted_partners_only must be true or false")
    
    await db.execute(
        update(APIKey).where(APIKey.id == key_id)
        .values(
            routing_priority=routing_priority,
            delivery_cost_bearer=delivery_cost_bearer,
            trusted_partners_only=trusted_only,
        )
    )
    await db.commit()
    
    return {
        "message": "Settings updated",
        "routing_priority": routing_priority,
        "delivery_cost_bearer": delivery_cost_bearer,
        "trusted_partners_only": trusted_only,
    }


