# /app/backend/routers/assets.py
# Auto-extracted from server.py — Assets endpoints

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


from services.vehicle_class import VEHICLE_TYPES as FLEET_VEHICLE_TYPES, normalize_vehicle_spec, size_label
from dependencies import ensure_feature

router = APIRouter(tags=['Assets'])


def _fuel_or_400(asset_type, fuel_type):
    """Optional for fleet assets (bicycles are 'none'); validated when given."""
    from services.vehicle_class import normalize_fuel_type
    try:
        return normalize_fuel_type(asset_type, fuel_type, required=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def _vehicle_spec_or_400(asset_type: str, size_class, wheels, seats) -> dict:
    try:
        return normalize_vehicle_spec(asset_type, size_class, wheels, seats)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# ==================== ASSET ENDPOINTS ====================


STORAGE_ASSET_TYPES = ["warehouse", "dark_store", "cold_storage", "fulfillment_centre", "mini_storage"]


@router.get("/api/assets")
async def get_assets(
    asset_type: Optional[str] = None,
    status: Optional[str] = None,
    city: Optional[str] = None,
    storage_category: Optional[str] = None,
    perishable_type: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Your own assets, plus bookable storage listings once storage is live.
    Drivers' personal vehicles and other owners' fleets are never listed."""
    from config import STORAGE_ENABLED
    visible = Asset.owner_id == user.id
    if STORAGE_ENABLED:
        visible = or_(visible, Asset.asset_type.in_(STORAGE_ASSET_TYPES))
    query = select(Asset).where(visible)
    
    if asset_type:
        query = query.where(Asset.asset_type == asset_type)
    if status:
        query = query.where(Asset.status == status)
    if city:
        query = query.where(Asset.city == city)
    if storage_category:
        query = query.where(Asset.storage_category == storage_category)
    if perishable_type:
        query = query.where(Asset.perishable_type == perishable_type)
    
    result = await db.execute(query)
    assets = result.scalars().all()
    
    return [{
        "id": a.id,
        "owner_id": a.owner_id if a.owner_id == user.id else None,
        "is_mine": a.owner_id == user.id,
        "name": a.name,
        "asset_type": a.asset_type,
        "status": a.status,
        "description": a.description,
        "location": {
            "address": a.address,
            "city": a.city,
            "state": a.state,
            "lat": a.lat,
            "lng": a.lng
        } if a.city else None,
        "floor_area_sqm": a.floor_area_sqm or 0,
        "volume_cbm": a.volume_cbm,
        "total_weight_kg": getattr(a, 'total_weight_kg', None) or 0,
        "capacity_mt": a.capacity_mt,
        "total_slots": a.total_slots,
        "available_slots": a.available_slots,
        "booked_slots": a.booked_slots,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "allowed_items": a.allowed_items or [],
        "price_per_km": a.price_per_km,
        "price_per_day": a.price_per_day,
        "price_per_slot": a.price_per_slot,
        "features": a.features or [],
        "is_trusted": a.is_trusted,
        "wheeler_type": a.wheeler_type,
        "size_class": a.size_class,
        "size_label": size_label(a.size_class),
        "seat_count": a.seat_count,
        "fuel_type": a.fuel_type,
        "registration_number": getattr(a, 'registration_number', None),
        "vehicle_make": getattr(a, 'vehicle_make', None),
        "vehicle_model": getattr(a, 'vehicle_model', None),
        "vehicle_year": getattr(a, 'vehicle_year', None),
        "last_service_date": str(getattr(a, 'last_service_date', None)) if getattr(a, 'last_service_date', None) else None,
        "next_service_due": str(getattr(a, 'next_service_due', None)) if getattr(a, 'next_service_due', None) else None,
        "photos": a.photos or [],
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in assets]

@router.post("/api/assets")
async def create_asset(
    asset_data: AssetCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Fleet vehicles and storage listings belong to Phase 2 (launch flags)
    ensure_feature("storage" if asset_data.asset_type in STORAGE_ASSET_TYPES else "fleet")

    # Ensure user has provider role
    if "provider" not in user.roles:
        new_roles = user.roles + ["provider"]
        await db.execute(
            update(User).where(User.id == user.id).values(roles=new_roles)
        )
    
    # Expand storage types
    STORAGE_TYPES = ["warehouse", "dark_store", "cold_storage", "fulfillment_centre", "mini_storage"]
    # Calculate slots for storage assets (1 slot = 1 sqm)
    total_slots = 0
    available_slots = 0
    floor_area_sqm = asset_data.floor_area_sqm or 0
    volume_cbm = asset_data.volume_cbm
    if asset_data.asset_type in STORAGE_TYPES:
        if asset_data.length_m and asset_data.width_m:
            slot_data = calculate_storage_slots(
                asset_data.length_m,
                asset_data.width_m,
                asset_data.height_m
            )
            floor_area_sqm = slot_data["floor_area_sqm"]
            total_slots = slot_data["raw_slots"]
            available_slots = slot_data["available_slots"]
            # Auto-calc volume if height provided and volume not manually set
            if asset_data.height_m and not volume_cbm:
                volume_cbm = round(floor_area_sqm * asset_data.height_m, 2)
        elif floor_area_sqm:
            total_slots = int(floor_area_sqm)
            available_slots = int(total_slots * 0.85)
    
    # Parse date strings for service dates
    from datetime import date as date_type
    def parse_date(ds):
        if not ds: return None
        try: return date_type.fromisoformat(ds)
        except: return None

    # Vehicles: size class ↔ wheels must agree; buses must declare seats
    spec = {"size_class": None, "wheels": asset_data.wheeler_type, "seats": asset_data.seat_count}
    fuel_type = None
    if asset_data.asset_type in FLEET_VEHICLE_TYPES:
        spec = _vehicle_spec_or_400(
            asset_data.asset_type, asset_data.size_class, asset_data.wheeler_type, asset_data.seat_count
        )
        fuel_type = _fuel_or_400(asset_data.asset_type, asset_data.fuel_type)

    asset = Asset(
        owner_id=user.id,
        name=asset_data.name,
        asset_type=asset_data.asset_type,
        description=asset_data.description,
        address=asset_data.location.address if asset_data.location else None,
        city=asset_data.location.city if asset_data.location else None,
        state=asset_data.location.state if asset_data.location else None,
        lat=asset_data.location.lat if asset_data.location else None,
        lng=asset_data.location.lng if asset_data.location else None,
        length_m=asset_data.length_m,
        width_m=asset_data.width_m,
        height_m=asset_data.height_m,
        floor_area_sqm=floor_area_sqm,
        volume_cbm=volume_cbm,
        total_weight_kg=asset_data.total_weight_kg or 0,
        capacity_mt=asset_data.capacity_mt,
        total_slots=total_slots,
        available_slots=available_slots,
        storage_category=asset_data.storage_category,
        perishable_type=asset_data.perishable_type,
        allowed_items=asset_data.allowed_items or [],
        price_per_km=asset_data.price_per_km,
        price_per_day=asset_data.price_per_day,
        price_per_slot=asset_data.price_per_slot,
        features=asset_data.features or [],
        wheeler_type=spec["wheels"],
        size_class=spec["size_class"],
        seat_count=spec["seats"],
        fuel_type=fuel_type,
        temperature=asset_data.temperature,
        registration_number=asset_data.registration_number,
        vehicle_make=asset_data.vehicle_make,
        vehicle_model=asset_data.vehicle_model,
        vehicle_year=asset_data.vehicle_year,
        last_service_date=parse_date(asset_data.last_service_date),
        next_service_due=parse_date(asset_data.next_service_due),
        photos=[u for u in (asset_data.photos or []) if u][:6],
        video_url=asset_data.video_url,
    )
    
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    
    return {
        "id": asset.id,
        "owner_id": asset.owner_id,
        "name": asset.name,
        "asset_type": asset.asset_type,
        "status": asset.status,
        "total_slots": asset.total_slots,
        "available_slots": asset.available_slots,
        "storage_category": asset.storage_category,
        "perishable_type": asset.perishable_type,
        "wheeler_type": asset.wheeler_type,
        "size_class": asset.size_class,
        "size_label": size_label(asset.size_class),
        "seat_count": asset.seat_count,
        "fuel_type": asset.fuel_type,
        "message": "Asset created successfully"
    }


# ── /api/assets/my and /api/assets/fleet MUST be above /api/assets/{asset_id} ──

@router.get("/api/assets/my")
async def get_my_assets(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all assets owned by the current user."""
    result = await db.execute(
        select(Asset).where(Asset.owner_id == user.id).order_by(Asset.created_at.desc())
    )
    assets = result.scalars().all()
    return [{
        "id": a.id,
        "owner_id": a.owner_id if a.owner_id == user.id else None,
        "is_mine": a.owner_id == user.id,
        "name": a.name,
        "asset_type": a.asset_type,
        "status": a.status,
        "description": a.description,
        "location": {
            "address": a.address,
            "city": a.city,
            "state": a.state,
            "lat": a.lat,
            "lng": a.lng
        } if a.city else None,
        "floor_area_sqm": a.floor_area_sqm or 0,
        "volume_cbm": a.volume_cbm,
        "total_weight_kg": getattr(a, 'total_weight_kg', None) or 0,
        "capacity_mt": a.capacity_mt,
        "total_slots": a.total_slots,
        "available_slots": a.available_slots,
        "booked_slots": a.booked_slots,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "allowed_items": a.allowed_items or [],
        "price_per_km": a.price_per_km,
        "price_per_day": a.price_per_day,
        "price_per_slot": a.price_per_slot,
        "features": a.features or [],
        "is_trusted": a.is_trusted,
        "wheeler_type": a.wheeler_type,
        "size_class": a.size_class,
        "size_label": size_label(a.size_class),
        "seat_count": a.seat_count,
        "fuel_type": a.fuel_type,
        "registration_number": getattr(a, 'registration_number', None),
        "vehicle_make": getattr(a, 'vehicle_make', None),
        "vehicle_model": getattr(a, 'vehicle_model', None),
        "vehicle_year": getattr(a, 'vehicle_year', None),
        "last_service_date": str(getattr(a, 'last_service_date', None)) if getattr(a, 'last_service_date', None) else None,
        "next_service_due": str(getattr(a, 'next_service_due', None)) if getattr(a, 'next_service_due', None) else None,
        "photos": a.photos or [],
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in assets]


@router.get("/api/assets/fleet")
async def get_fleet(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all vehicle assets for the current provider, with job stats."""
    result = await db.execute(
        select(Asset).where(and_(Asset.owner_id == user.id, Asset.asset_type.in_(FLEET_VEHICLE_TYPES)))
    )
    vehicles = result.scalars().all()

    fleet = []
    for v in vehicles:
        from services.order_scope import orders_for_assets_filter
        orders_result = await db.execute(
            select(Order).where(orders_for_assets_filter([v.id]))
        )
        all_orders = orders_result.scalars().all()
        completed = sum(1 for o in all_orders if o.status == "delivered")
        active = sum(1 for o in all_orders if o.status in ["matched", "driver_assigned", "in_transit"])

        fleet.append({
            "id": v.id,
            "name": v.name,
            "asset_type": v.asset_type,
            "status": v.status,
            "description": v.description,
            "location": {"address": v.address, "city": v.city, "state": v.state} if v.city else None,
            "wheeler_type": v.wheeler_type,
            "size_class": v.size_class,
            "size_label": size_label(v.size_class),
            "seat_count": v.seat_count,
            "fuel_type": v.fuel_type,
            "registration_number": getattr(v, 'registration_number', None),
            "vehicle_make": getattr(v, 'vehicle_make', None),
            "vehicle_model": getattr(v, 'vehicle_model', None),
            "vehicle_year": getattr(v, 'vehicle_year', None),
            "last_service_date": str(getattr(v, 'last_service_date', None)) if getattr(v, 'last_service_date', None) else None,
            "next_service_due": str(getattr(v, 'next_service_due', None)) if getattr(v, 'next_service_due', None) else None,
            "price_per_km": v.price_per_km,
            "features": v.features or [],
            "is_trusted": v.is_trusted,
            "total_weight_kg": getattr(v, 'total_weight_kg', None) or 0,
            "stats": {
                "completed_jobs": completed,
                "active_jobs": active,
                "total_jobs": len(all_orders)
            },
            "created_at": v.created_at.isoformat() if v.created_at else None
        })

    total = len(fleet)
    available = sum(1 for v in fleet if v["status"] == "available")
    maintenance = sum(1 for v in fleet if v["status"] == "maintenance")
    busy = sum(1 for v in fleet if v["status"] == "busy")
    utilisation = round((busy / total * 100) if total > 0 else 0, 1)

    return {
        "vehicles": fleet,
        "summary": {
            "total": total, "available": available, "busy": busy,
            "maintenance": maintenance, "utilisation_pct": utilisation
        }
    }

@router.get("/api/assets/{asset_id}")
async def get_asset(asset_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    return {
        "id": asset.id,
        "owner_id": asset.owner_id,
        "name": asset.name,
        "asset_type": asset.asset_type,
        "status": asset.status,
        "description": asset.description,
        "location": {
            "address": asset.address,
            "city": asset.city,
            "state": asset.state,
            "lat": asset.lat,
            "lng": asset.lng
        } if asset.city else None,
        "floor_area_sqm": asset.floor_area_sqm or 0,
        "volume_cbm": asset.volume_cbm,
        "total_weight_kg": getattr(asset, 'total_weight_kg', None) or getattr(asset, 'total_weight', 0),
        "capacity_mt": asset.capacity_mt,
        "total_slots": asset.total_slots,
        "available_slots": asset.available_slots,
        "booked_slots": asset.booked_slots,
        "storage_category": asset.storage_category,
        "perishable_type": asset.perishable_type,
        "allowed_items": asset.allowed_items or [],
        "price_per_km": asset.price_per_km,
        "price_per_day": asset.price_per_day,
        "price_per_slot": asset.price_per_slot,
        "features": asset.features or [],
        "is_trusted": asset.is_trusted,
        "wheeler_type": asset.wheeler_type,
        "size_class": asset.size_class,
        "size_label": size_label(asset.size_class),
        "seat_count": asset.seat_count,
        "fuel_type": asset.fuel_type,
        "registration_number": getattr(asset, 'registration_number', None),
        "vehicle_make": getattr(asset, 'vehicle_make', None),
        "vehicle_model": getattr(asset, 'vehicle_model', None),
        "vehicle_year": getattr(asset, 'vehicle_year', None),
        "last_service_date": str(getattr(asset, 'last_service_date', None)) if getattr(asset, 'last_service_date', None) else None,
        "next_service_due": str(getattr(asset, 'next_service_due', None)) if getattr(asset, 'next_service_due', None) else None,
    }

@router.put("/api/assets/{asset_id}")
async def update_asset(
    asset_id: str,
    asset_data: AssetCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.owner_id == user.id))
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or not authorized")
    
    # Update fields
    update_data = {
        "name": asset_data.name,
        "description": asset_data.description,
        "features": asset_data.features or []
    }
    
    if asset_data.location:
        update_data.update({
            "address": asset_data.location.address,
            "city": asset_data.location.city,
            "state": asset_data.location.state,
            "lat": asset_data.location.lat,
            "lng": asset_data.location.lng
        })
    
    if asset_data.price_per_km:
        update_data["price_per_km"] = asset_data.price_per_km
    if asset_data.price_per_day:
        update_data["price_per_day"] = asset_data.price_per_day
    if asset_data.price_per_slot:
        update_data["price_per_slot"] = asset_data.price_per_slot

    # Re-validate the vehicle spec when any size/wheel/seat field is sent
    if asset.asset_type in FLEET_VEHICLE_TYPES and (
        asset_data.size_class or asset_data.wheeler_type or asset_data.seat_count
    ):
        spec = _vehicle_spec_or_400(
            asset.asset_type,
            asset_data.size_class or (
                asset.size_class if asset_data.wheeler_type in (None, 4) and asset.size_class else None
            ),
            asset_data.wheeler_type or (asset.wheeler_type if not asset_data.size_class else None),
            asset_data.seat_count if asset_data.seat_count is not None else asset.seat_count,
        )
        update_data.update({
            "size_class": spec["size_class"],
            "wheeler_type": spec["wheels"],
            "seat_count": spec["seats"],
        })
    
    if asset.asset_type in FLEET_VEHICLE_TYPES and asset_data.fuel_type:
        update_data["fuel_type"] = _fuel_or_400(asset.asset_type, asset_data.fuel_type)

    await db.execute(update(Asset).where(Asset.id == asset_id).values(**update_data))
    await db.commit()
    
    return {"message": "Asset updated", "id": asset_id}

@router.delete("/api/assets/{asset_id}")
async def delete_asset(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.owner_id == user.id))
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or not authorized")
    
    await db.execute(delete(Asset).where(Asset.id == asset_id))
    await db.commit()
    
    return {"message": "Asset deleted", "id": asset_id}

@router.put("/api/assets/{asset_id}/status")
async def update_asset_status(
    asset_id: str,
    new_status: Optional[str] = None,
    status: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Set an asset's status (?status= or legacy ?new_status=)."""
    new_status = (new_status or status or "").strip().lower()
    allowed = {s.value for s in AssetStatus}
    if new_status not in allowed:
        raise HTTPException(status_code=422, detail=f"status must be one of: {', '.join(sorted(allowed))}")
    result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.owner_id == user.id))
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    await db.execute(update(Asset).where(Asset.id == asset_id).values(status=new_status))
    await db.commit()
    
    return {"message": "Status updated", "status": new_status}


