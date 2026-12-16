# /app/backend/routers/driver_vehicle.py
# Auto-extracted from server.py — Driver Vehicle endpoints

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


from services.vehicle_class import (
    VEHICLE_TYPES as ALL_VEHICLE_TYPES, normalize_vehicle_spec, size_label, normalize_fuel_type, FUEL_LABELS,
    normalize_body_type, normalize_color, BODY_TYPES,
)
from services.driver_asset import sync_driver_asset


router = APIRouter(tags=['Driver Vehicle'])

# Drivers drive road vehicles — drones are fleet-only
DRIVER_VEHICLE_TYPES = [t for t in ALL_VEHICLE_TYPES if t != "drone"]


def _validated_spec(body: DriverVehicleRequest, current_fuel: str | None = None,
                    current_body: str | None = None, current_color: str | None = None) -> dict:
    vtype = body.vehicle_type.lower().strip()
    if vtype not in DRIVER_VEHICLE_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid vehicle type. Must be one of: {DRIVER_VEHICLE_TYPES}")
    try:
        spec = normalize_vehicle_spec(vtype, body.vehicle_size_class, body.vehicle_wheels, body.vehicle_seats)
        # an edit that doesn't resend the fuel type keeps the one on file
        spec["fuel_type"] = normalize_fuel_type(vtype, body.vehicle_fuel_type or current_fuel)
        spec["body_type"] = normalize_body_type(vtype, body.vehicle_body_type or current_body)
        spec["color"] = normalize_color(vtype, body.vehicle_color or current_color)
        return spec
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def _vehicle_view(u: User) -> dict:
    return {
        "vehicle_type": u.vehicle_type,
        "vehicle_size_class": u.vehicle_size_class,
        "vehicle_size_label": size_label(u.vehicle_size_class),
        "vehicle_wheels": u.vehicle_wheels,
        "vehicle_seats": u.vehicle_seats,
        "vehicle_fuel_type": u.vehicle_fuel_type,
        "vehicle_fuel_label": FUEL_LABELS.get(u.vehicle_fuel_type) if u.vehicle_fuel_type else None,
        "vehicle_plate": u.vehicle_plate,
        "vehicle_make": u.vehicle_make,
        "vehicle_model_name": u.vehicle_model_name,
        "vehicle_year": u.vehicle_year,
        "vehicle_color": u.vehicle_color,
        "vehicle_body_type": u.vehicle_body_type,
        "vehicle_body_label": BODY_TYPES.get(u.vehicle_body_type) if u.vehicle_body_type else None,
        "vehicle_photo_url": u.vehicle_photo_url,
    }

# ==================== DRIVER VEHICLE ONBOARDING (inDrive-style) ====================


@router.get("/api/driver/vehicle")
async def get_driver_vehicle(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get the current driver's vehicle info."""
    if user.active_role not in ("driver",):
        raise HTTPException(status_code=403, detail="Only drivers can access vehicle info")
    
    return {
        **_vehicle_view(user),
        "driver_licence_url": user.driver_licence_url,
        "driver_onboarding_complete": user.driver_onboarding_complete,
    }


def _required_photo(body, user) -> str:
    """Every vehicle needs a photo (senders and admins see what will arrive).
    An edit without a new photo keeps the one already on file."""
    photo = (body.vehicle_photo_url or "").strip() or (user.vehicle_photo_url or "").strip()
    if not photo:
        raise HTTPException(status_code=422, detail="Add a clear photo of your vehicle (front view, plate visible).")
    if len(photo) > 500:
        raise HTTPException(status_code=422, detail="Vehicle photo URL is too long")
    return photo


@router.post("/api/driver/vehicle")
async def submit_driver_vehicle(
    body: DriverVehicleRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Submit vehicle details (post-registration onboarding). Marks driver onboarding as complete."""
    if user.active_role not in ("driver",):
        raise HTTPException(status_code=403, detail="Only drivers can submit vehicle info")
    
    spec = _validated_spec(body, current_body=user.vehicle_body_type, current_color=user.vehicle_color)
    previous_plate = user.vehicle_plate
    photo = _required_photo(body, user)
    
    await db.execute(
        update(User).where(User.id == user.id).values(
            vehicle_type=body.vehicle_type.lower(),
            vehicle_size_class=spec["size_class"],
            vehicle_wheels=spec["wheels"],
            vehicle_seats=spec["seats"],
            vehicle_fuel_type=spec["fuel_type"],
            vehicle_plate=body.vehicle_plate.upper().strip(),
            vehicle_make=(body.vehicle_make or "").strip(),
            vehicle_model_name=(body.vehicle_model_name or "").strip(),
            vehicle_year=body.vehicle_year,
            vehicle_color=spec["color"],
            vehicle_body_type=spec["body_type"],
            vehicle_photo_url=photo,
            # an edit that doesn't resend the licence keeps the one on file
            driver_licence_url=body.driver_licence_url or user.driver_licence_url,
            driver_onboarding_complete=True,
        )
    )
    
    # Refresh user
    result = await db.execute(
        select(User).where(User.id == user.id).execution_options(populate_existing=True)
    )
    updated_user = result.scalar_one()
    
    # P0-6: the matcher needs an available delivery Asset — create/update it atomically
    await sync_driver_asset(db, updated_user, previous_plate=previous_plate)
    await db.commit()
    
    return {
        "message": "Vehicle details submitted successfully",
        "driver_onboarding_complete": True,
        "vehicle": _vehicle_view(updated_user),
    }


@router.put("/api/driver/vehicle")
async def update_driver_vehicle(
    body: DriverVehicleRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update vehicle details for an already-onboarded driver."""
    if user.active_role not in ("driver",):
        raise HTTPException(status_code=403, detail="Only drivers can update vehicle info")
    
    spec = _validated_spec(body, current_fuel=user.vehicle_fuel_type,
                           current_body=user.vehicle_body_type, current_color=user.vehicle_color)
    previous_plate = user.vehicle_plate
    photo = _required_photo(body, user)
    
    await db.execute(
        update(User).where(User.id == user.id).values(
            vehicle_type=body.vehicle_type.lower(),
            vehicle_size_class=spec["size_class"],
            vehicle_wheels=spec["wheels"],
            vehicle_seats=spec["seats"],
            vehicle_fuel_type=spec["fuel_type"],
            vehicle_plate=body.vehicle_plate.upper().strip(),
            vehicle_make=(body.vehicle_make or "").strip(),
            vehicle_model_name=(body.vehicle_model_name or "").strip(),
            vehicle_year=body.vehicle_year,
            vehicle_color=spec["color"],
            vehicle_body_type=spec["body_type"],
            vehicle_photo_url=photo,
            # an edit that doesn't resend the licence keeps the one on file
            driver_licence_url=body.driver_licence_url or user.driver_licence_url,
        )
    )
    # P0-6: keep the driver's delivery Asset in step with the vehicle details
    refreshed = (await db.execute(
        select(User).where(User.id == user.id).execution_options(populate_existing=True)
    )).scalar_one()
    await sync_driver_asset(db, refreshed, previous_plate=previous_plate)
    await db.commit()
    
    return {"message": "Vehicle details updated", "vehicle": {
        "vehicle_type": body.vehicle_type.lower(),
        "vehicle_size_class": spec["size_class"],
        "vehicle_size_label": size_label(spec["size_class"]),
        "vehicle_wheels": spec["wheels"],
        "vehicle_seats": spec["seats"],
        "vehicle_fuel_type": spec["fuel_type"],
        "vehicle_fuel_label": FUEL_LABELS.get(spec["fuel_type"]),
        "vehicle_color": spec["color"],
        "vehicle_body_type": spec["body_type"],
    }}


@router.get("/api/vehicle-classes")
async def get_vehicle_classes():
    """strapQ vehicle size scale (micro → xx_large), wheel options and per-type defaults."""
    from services.vehicle_class import catalog
    return catalog()


