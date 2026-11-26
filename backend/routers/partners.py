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
from services.coverage import coverage_check, static_price, resolve_state


from dependencies import require_feature

# Phase 2 (logistics providers): routes below are gated by PROVIDERS_ENABLED.
router = APIRouter(tags=['Partners'])

# ==================== LOGISTICS PARTNER ENDPOINTS ====================

@router.post("/api/logistics-partners", dependencies=[Depends(require_feature("providers"))])
async def register_logistics_partner(
    partner_data: LogisticsPartnerCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Register as a logistics partner for B2B services"""
    
    # One carrier listing per company — edit it via PUT /api/logistics-partners/me
    existing = (await db.execute(
        select(LogisticsPartner.id).where(LogisticsPartner.user_id == user.id).limit(1)
    )).scalar()
    if existing:
        raise HTTPException(status_code=409, detail="You already have a carrier listing — edit it instead")
    if not partner_data.coverage_states and not partner_data.coverage_zones:
        raise HTTPException(status_code=400, detail="Pick at least one state you deliver in")
    
    # Add logistics role
    if "logistics" not in user.roles:
        new_roles = user.roles + ["logistics"]
        await db.execute(
            update(User).where(User.id == user.id).values(roles=new_roles)
        )
    # A carrier listing means the company moves goods
    if not user.offers_transportation:
        await db.execute(
            update(User).where(User.id == user.id).values(offers_transportation=True)
        )
    
    partner = LogisticsPartner(
        user_id=user.id,
        business_name=partner_data.business_name or user.business_name or user.full_name,
        description=partner_data.description,
        coverage_states=partner_data.coverage_states or [],
        coverage_zones=[z.model_dump() for z in (partner_data.coverage_zones or [])],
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

@router.get("/api/logistics-partners", dependencies=[Depends(require_feature("providers"))])
async def list_logistics_partners(
    city: Optional[str] = None,
    state: Optional[str] = None,
    pickup_city: Optional[str] = None,
    pickup_state: Optional[str] = None,
    delivery_city: Optional[str] = None,
    delivery_state: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """List available logistics partners.

    - `state` / `city`: carriers serving that place.
    - `pickup_*` + `delivery_*`: only carriers that can take this route (state-checked,
      plus any specific city routes), each with its `static_price` for the route.
    """
    result = await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.is_active == True)
    )
    partners = result.scalars().all()
    
    # Serving a single place (state, or a city resolved to its state)
    if city or state:
        place_state = resolve_state(state, city)
        c = (city or "").strip().lower()
        partners = [
            p for p in partners
            if (place_state and place_state in (p.coverage_states or []))
            or any(c and (c in {x.lower() for x in (z.get("origin_cities") or [])}
                          or c in {x.lower() for x in (z.get("destination_cities") or [])})
                   for z in (p.coverage_zones or []))
        ]

    # Serving a route
    route = dict(pickup_city=pickup_city, pickup_state=pickup_state,
                 delivery_city=delivery_city, delivery_state=delivery_state)
    has_route = (pickup_city or pickup_state) and (delivery_city or delivery_state)
    if has_route:
        partners = [p for p in partners if coverage_check(p, strict=False, **route)[0]]
    
    # Fleet size / drivers online right now, per company (managed drivers + owner)
    owner_ids = [p.user_id for p in partners]
    fleet, online = {}, {}
    if owner_ids:
        rows = await db.execute(
            select(User.company_id, User.driver_status, func.count())
            .where(User.company_id.in_(owner_ids))
            .group_by(User.company_id, User.driver_status)
        )
        for company_id, status, n in rows.all():
            fleet[company_id] = fleet.get(company_id, 0) + n
            if status == "online":
                online[company_id] = online.get(company_id, 0) + n

    return [{
        "id": p.id,
        "business_name": p.business_name,
        "description": p.description,
        "is_verified": p.is_verified,
        "rating": p.rating,
        "completed_jobs": p.completed_jobs,
        "pricing_model": p.pricing_model,
        "coverage_states": p.coverage_states or [],
        "coverage_zones": p.coverage_zones,
        # Rate card (the wizard's estimate must match calculate_delivery_price)
        "static_rates": p.static_rates or {},
        "static_price": static_price(p, **route) if has_route and p.pricing_model == "static" else None,
        "base_drop_fee": float(p.base_drop_fee or 0),
        "price_per_km": float(p.price_per_km or 0),
        "price_per_slot": float(p.price_per_slot or 0),
        # Dispatch policy
        "allow_driver_negotiation": bool(p.allow_driver_negotiation),
        "negotiation_max_markup_pct": int(p.negotiation_max_markup_pct or 0),
        "fleet_size": fleet.get(p.user_id, 0),
        "drivers_online": online.get(p.user_id, 0),
    } for p in partners]


def _dispatch_settings(p: LogisticsPartner) -> dict:
    return {
        "id": p.id,
        "business_name": p.business_name,
        "pricing_model": p.pricing_model,
        "allow_driver_negotiation": bool(p.allow_driver_negotiation),
        "negotiation_max_markup_pct": int(p.negotiation_max_markup_pct or 0),
        "max_orders_per_driver": int(p.max_orders_per_driver or 1),
    }


def _listing(p: LogisticsPartner) -> dict:
    """Full carrier listing as the owner edits it (dispatch settings included)."""
    return {
        **_dispatch_settings(p),
        "description": p.description,
        "is_active": bool(p.is_active),
        "is_verified": bool(p.is_verified),
        "coverage_states": p.coverage_states or [],
        "coverage_zones": p.coverage_zones or [],
        "static_rates": p.static_rates or {},
        "base_drop_fee": float(p.base_drop_fee or 0),
        "price_per_km": float(p.price_per_km or 0),
        "price_per_slot": float(p.price_per_slot or 0),
        "completed_jobs": p.completed_jobs or 0,
        "rating": p.rating or 0,
    }


async def _my_partner(user: User, db: AsyncSession, partner_id: Optional[str] = None) -> LogisticsPartner:
    q = select(LogisticsPartner).where(LogisticsPartner.user_id == user.id)
    if partner_id:
        q = q.where(LogisticsPartner.id == partner_id)
    partner = (await db.execute(q.order_by(LogisticsPartner.created_at).limit(1))).scalars().first()
    if not partner:
        raise HTTPException(status_code=404, detail="Register as a logistics partner first")
    return partner


@router.get("/api/logistics-partners/me", dependencies=[Depends(require_feature("providers"))])
async def get_my_partner_profile(
    partner_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """The caller's carrier listing incl. dispatch settings (404 if not registered).

    Older accounts may own several listings — `listings` names them all so the
    UI can switch with ?partner_id=.
    """
    partner = await _my_partner(user, db, partner_id)
    owned = (await db.execute(
        select(LogisticsPartner.id, LogisticsPartner.business_name)
        .where(LogisticsPartner.user_id == user.id).order_by(LogisticsPartner.created_at)
    )).all()
    return {**_listing(partner), "listings": [{"id": i, "business_name": n} for i, n in owned]}


@router.put("/api/logistics-partners/me", dependencies=[Depends(require_feature("providers"))])
async def update_my_partner_profile(
    body: LogisticsPartnerUpdate,
    partner_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Edit the carrier listing merchants see (coverage, rates, description)."""
    partner = await _my_partner(user, db, partner_id)
    changes = body.model_dump(exclude_none=True)
    if "business_name" in changes and not changes["business_name"].strip():
        raise HTTPException(status_code=400, detail="Business name can't be empty")
    states_after = changes.get("coverage_states", partner.coverage_states)
    zones_after = changes.get("coverage_zones", partner.coverage_zones)
    if ("coverage_states" in changes or "coverage_zones" in changes) and not states_after and not zones_after:
        raise HTTPException(status_code=400, detail="Pick at least one state you deliver in")
    for field, value in changes.items():
        setattr(partner, field, value)
    await db.commit()
    await db.refresh(partner)
    return _listing(partner)


@router.put("/api/logistics-partners/me/dispatch-settings", dependencies=[Depends(require_feature("providers"))])
async def update_my_dispatch_settings(
    body: PartnerDispatchSettings,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """How the company's drivers handle jobs: negotiation on/off, price cap, orders per driver.

    Managed drivers belong to the provider account, so the policy is applied to
    every company profile that account owns to keep it consistent.
    """
    partner = await _my_partner(user, db)
    owned = (await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.user_id == user.id)
    )).scalars().all()
    for p in owned:
        for field, value in body.dict(exclude_none=True).items():
            setattr(p, field, value)
    await db.commit()
    return _dispatch_settings(partner)

@router.post("/api/logistics-partners/{partner_id}/connect", dependencies=[Depends(require_feature("providers"))])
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

@router.put("/api/logistics-partners/connections/{connection_id}", dependencies=[Depends(require_feature("providers"))])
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

@router.get("/api/carrier-roster", dependencies=[Depends(require_feature("providers"))])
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


@router.delete("/api/carrier-roster/{connection_id}", dependencies=[Depends(require_feature("providers"))])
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


@router.put("/api/carrier-roster/{connection_id}/priority", dependencies=[Depends(require_feature("providers"))])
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


