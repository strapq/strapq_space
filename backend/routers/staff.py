# /app/backend/routers/staff.py
# Auto-extracted from server.py — Asset Staff endpoints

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


router = APIRouter(tags=['Asset Staff'])

# ==================== ASSET STAFF / TEAM MANAGEMENT ====================
# Warehouse owners, fleet managers, and combined operators can add
# staff members to specific assets with fine-grained permissions.

STAFF_ROLE_DEFAULTS = {
    # Role → default permissions (can be overridden per invite)
    "manager":    ["confirm_receipt", "manage_bookings", "update_occupancy", "view_iot", "manage_iot", "update_status", "manage_drivers"],
    "gatekeeper": ["confirm_receipt", "update_occupancy"],
    "staff":      ["update_occupancy", "update_status", "view_only"],
    "security":   ["view_only"],
    "driver_lead":["manage_drivers", "update_status", "view_only"],
}

ALL_PERMISSIONS = [
    "confirm_receipt", "manage_bookings", "update_occupancy",
    "view_iot", "manage_iot", "manage_drivers", "update_status", "view_only"
]


class InviteStaffRequest(BaseModel):
    staff_email: str              # Platform email of user to invite
    staff_role: str               # manager | gatekeeper | staff | security | driver_lead
    label: Optional[str] = None   # Optional display label (e.g. "Night Gate Manager")
    permissions: Optional[List[str]] = None  # Override defaults if needed


class UpdateStaffPermissionsRequest(BaseModel):
    permissions: List[str]
    label: Optional[str] = None


def _validate_permissions(permissions: list):
    invalid = [p for p in permissions if p not in ALL_PERMISSIONS]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid permissions: {invalid}. Valid: {ALL_PERMISSIONS}")


@router.post("/api/assets/{asset_id}/staff")
async def invite_asset_staff(
    asset_id: str,
    body: InviteStaffRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Invite a registered strapQ user as a staff member for a specific asset.
    Works for both storage buildings and vehicle/fleet assets.
    The invited user receives a notification and must accept the invite.
    """
    # Verify asset ownership
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    if not asset or asset.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Asset not found or not yours")

    if body.staff_role not in STAFF_ROLE_DEFAULTS:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {list(STAFF_ROLE_DEFAULTS.keys())}")

    # Find the user to invite by email
    staff_result = await db.execute(select(User).where(User.email == body.staff_email))
    staff_user = staff_result.scalar_one_or_none()
    if not staff_user:
        raise HTTPException(status_code=404, detail=f"No strapQ user found with email '{body.staff_email}'. They must be registered first.")
    if staff_user.id == user.id:
        raise HTTPException(status_code=400, detail="You cannot invite yourself as staff")

    # Check for existing active/pending entry
    existing_result = await db.execute(
        select(AssetStaff).where(
            and_(AssetStaff.asset_id == asset_id, AssetStaff.staff_user_id == staff_user.id)
        )
    )
    existing = existing_result.scalar_one_or_none()
    if existing and existing.status in ("pending", "active"):
        raise HTTPException(status_code=409, detail=f"This user already has a {existing.status} staff entry for this asset")

    # Resolve permissions
    permissions = body.permissions or STAFF_ROLE_DEFAULTS[body.staff_role]
    _validate_permissions(permissions)

    staff_entry = AssetStaff(
        asset_id=asset_id,
        owner_id=user.id,
        staff_user_id=staff_user.id,
        staff_role=body.staff_role,
        permissions=permissions,
        label=body.label,
        status="pending",
        invited_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    db.add(staff_entry)
    await db.commit()
    await db.refresh(staff_entry)

    await notify_user(
        staff_user.id,
        f"Staff Invitation — {asset.name}",
        f"{user.full_name} has invited you as {body.staff_role} at {asset.name}. Accept in your dashboard.",
        f"/staff-invites",
        db
    )

    return {
        "id": staff_entry.id,
        "asset_id": asset_id,
        "asset_name": asset.name,
        "asset_type": asset.asset_type,
        "staff_user_id": staff_user.id,
        "staff_name": staff_user.full_name,
        "staff_email": staff_user.email,
        "staff_role": body.staff_role,
        "permissions": permissions,
        "label": body.label,
        "status": "pending",
        "message": f"Invitation sent to {staff_user.full_name}. They will need to accept in their dashboard.",
    }


@router.get("/api/assets/{asset_id}/staff")
async def list_asset_staff(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all staff members for an asset.
    Owner sees full details. Staff members see only their own entry.
    """
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    is_owner = asset.owner_id == user.id
    is_admin = "admin" in (user.roles or [])

    staff_result = await db.execute(
        select(AssetStaff).where(AssetStaff.asset_id == asset_id)
        .order_by(AssetStaff.created_at.desc())
    )
    all_staff = staff_result.scalars().all()

    # Non-owners only see their own entry
    if not is_owner and not is_admin:
        all_staff = [s for s in all_staff if s.staff_user_id == user.id]
        if not all_staff:
            raise HTTPException(status_code=403, detail="Not authorised for this asset")

    # Enrich with staff user names
    enriched = []
    for s in all_staff:
        user_result = await db.execute(select(User).where(User.id == s.staff_user_id))
        staff_user = user_result.scalar_one_or_none()
        enriched.append({
            "id": s.id,
            "staff_user_id": s.staff_user_id,
            "staff_name": staff_user.full_name if staff_user else "Unknown",
            "staff_email": staff_user.email if staff_user else None,
            "staff_role": s.staff_role,
            "permissions": s.permissions or [],
            "label": s.label,
            "status": s.status,
            "invited_at": s.invited_at.isoformat() if s.invited_at else None,
            "accepted_at": s.accepted_at.isoformat() if s.accepted_at else None,
        })

    return {
        "asset_id": asset_id,
        "asset_name": asset.name,
        "asset_type": asset.asset_type,
        "staff": enriched,
        "total": len(enriched),
    }


@router.post("/api/staff-invites/{staff_id}/accept")
async def accept_staff_invite(
    staff_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Accept a staff invitation. The invited user calls this endpoint."""
    result = await db.execute(select(AssetStaff).where(AssetStaff.id == staff_id))
    staff_entry = result.scalar_one_or_none()
    if not staff_entry or staff_entry.staff_user_id != user.id:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if staff_entry.status != "pending":
        raise HTTPException(status_code=409, detail=f"Invitation is already {staff_entry.status}")

    await db.execute(update(AssetStaff).where(AssetStaff.id == staff_id).values(
        status="active", accepted_at=datetime.now(timezone.utc)
    ))
    await db.commit()

    # Notify the asset owner
    asset_result = await db.execute(select(Asset).where(Asset.id == staff_entry.asset_id))
    asset = asset_result.scalar_one_or_none()
    await notify_user(
        staff_entry.owner_id,
        "Staff Invite Accepted",
        f"{user.full_name} has accepted the {staff_entry.staff_role} role for {asset.name if asset else 'your asset'}.",
        f"/assets/{staff_entry.asset_id}",
        db
    )

    return {
        "status": "active",
        "message": f"You are now active as {staff_entry.staff_role} for this asset.",
        "permissions": staff_entry.permissions or [],
    }


@router.post("/api/staff-invites/{staff_id}/decline")
async def decline_staff_invite(
    staff_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Decline a staff invitation."""
    result = await db.execute(select(AssetStaff).where(AssetStaff.id == staff_id))
    staff_entry = result.scalar_one_or_none()
    if not staff_entry or staff_entry.staff_user_id != user.id:
        raise HTTPException(status_code=404, detail="Invitation not found")

    await db.execute(update(AssetStaff).where(AssetStaff.id == staff_id).values(status="revoked"))
    await db.commit()
    return {"status": "declined"}


@router.patch("/api/assets/{asset_id}/staff/{staff_id}")
async def update_staff_permissions(
    asset_id: str,
    staff_id: str,
    body: UpdateStaffPermissionsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Asset owner updates a staff member's permissions or label."""
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    if not asset or asset.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorised")

    result = await db.execute(
        select(AssetStaff).where(and_(AssetStaff.id == staff_id, AssetStaff.asset_id == asset_id))
    )
    staff_entry = result.scalar_one_or_none()
    if not staff_entry:
        raise HTTPException(status_code=404, detail="Staff entry not found")

    _validate_permissions(body.permissions)
    updates = {"permissions": body.permissions}
    if body.label is not None:
        updates["label"] = body.label
    await db.execute(update(AssetStaff).where(AssetStaff.id == staff_id).values(**updates))
    await db.commit()

    await notify_user(
        staff_entry.staff_user_id,
        f"Permissions Updated — {asset.name}",
        f"Your permissions at {asset.name} have been updated by the owner.",
        f"/staff-invites",
        db
    )
    return {"status": "updated", "permissions": body.permissions, "label": body.label}


@router.delete("/api/assets/{asset_id}/staff/{staff_id}")
async def revoke_asset_staff(
    asset_id: str,
    staff_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Remove / revoke a staff member from an asset. Owner or the staff member themselves can revoke."""
    result = await db.execute(
        select(AssetStaff).where(and_(AssetStaff.id == staff_id, AssetStaff.asset_id == asset_id))
    )
    staff_entry = result.scalar_one_or_none()
    if not staff_entry:
        raise HTTPException(status_code=404, detail="Staff entry not found")

    # Asset owner OR the staff member themselves can revoke
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    is_owner = asset and asset.owner_id == user.id
    is_self  = staff_entry.staff_user_id == user.id

    if not is_owner and not is_self and "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Not authorised to revoke this staff entry")

    await db.execute(update(AssetStaff).where(AssetStaff.id == staff_id).values(
        status="revoked", revoked_at=datetime.now(timezone.utc)
    ))
    await db.commit()

    if is_owner and not is_self:
        await notify_user(
            staff_entry.staff_user_id,
            "Staff Access Revoked",
            f"Your access to {asset.name if asset else 'an asset'} has been revoked by the owner.",
            "/staff-invites", db
        )

    return {"status": "revoked"}


@router.get("/api/staff-invites")
async def my_staff_invites(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all assets I am staff on (pending + active), grouped by status."""
    result = await db.execute(
        select(AssetStaff).where(AssetStaff.staff_user_id == user.id)
        .order_by(AssetStaff.invited_at.desc())
    )
    entries = result.scalars().all()

    enriched = []
    for s in entries:
        asset_result = await db.execute(select(Asset).where(Asset.id == s.asset_id))
        asset = asset_result.scalar_one_or_none()
        owner_result = await db.execute(select(User).where(User.id == s.owner_id))
        owner = owner_result.scalar_one_or_none()
        enriched.append({
            "id": s.id,
            "asset_id": s.asset_id,
            "asset_name": asset.name if asset else None,
            "asset_type": asset.asset_type if asset else None,
            "asset_city": asset.city if asset else None,
            "owner_name": owner.full_name if owner else None,
            "staff_role": s.staff_role,
            "permissions": s.permissions or [],
            "label": s.label,
            "status": s.status,
            "invited_at": s.invited_at.isoformat() if s.invited_at else None,
            "accepted_at": s.accepted_at.isoformat() if s.accepted_at else None,
        })

    pending = [e for e in enriched if e["status"] == "pending"]
    active  = [e for e in enriched if e["status"] == "active"]
    return {
        "pending_invites": pending,
        "active_positions": active,
        "total_pending": len(pending),
        "total_active": len(active),
    }


@router.get("/api/assets/overview")
async def my_assets_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Combined dashboard overview for operators with both buildings and fleet.
    Returns owned assets split by category, plus assets they staff.
    A single operator with warehouses + vehicles gets one unified view.
    """
    STORAGE_TYPES = {"warehouse", "dark_store", "cold_storage", "fulfillment_centre", "mini_storage"}
    VEHICLE_TYPES = {"truck", "minivan", "van", "bike", "drone", "tanker", "bicycle",
                     "reefer_truck", "motorcycle", "car", "bus"}

    result = await db.execute(select(Asset).where(Asset.owner_id == user.id))
    all_owned = result.scalars().all()

    buildings = [a for a in all_owned if a.asset_type in STORAGE_TYPES]
    vehicles  = [a for a in all_owned if a.asset_type in VEHICLE_TYPES]

    # Assets I manage as staff
    staff_result = await db.execute(
        select(AssetStaff).where(
            and_(AssetStaff.staff_user_id == user.id, AssetStaff.status == "active")
        )
    )
    staff_entries = staff_result.scalars().all()
    staffed_asset_ids = [s.asset_id for s in staff_entries]

    def _brief(a: Asset):
        return {
            "id": a.id, "name": a.name, "asset_type": a.asset_type,
            "status": a.status, "city": a.city, "state": a.state,
            "vetting_status": getattr(a, "vetting_status", None),
            "vetting_score": getattr(a, "vetting_score", 0),
            "available_slots": a.available_slots,
            "total_slots": a.total_slots,
            "occupancy_pct": getattr(a, "occupancy_pct", 0),
            "rental_mode": getattr(a, "rental_mode", "full"),
        }

    return {
        "has_buildings": len(buildings) > 0,
        "has_fleet": len(vehicles) > 0,
        "is_combined_operator": len(buildings) > 0 and len(vehicles) > 0,
        "buildings": [_brief(a) for a in buildings],
        "vehicles": [_brief(a) for a in vehicles],
        "buildings_count": len(buildings),
        "vehicles_count": len(vehicles),
        "staffed_assets": staffed_asset_ids,
        "staffed_count": len(staffed_asset_ids),
        "summary": {
            "total_building_slots": sum(a.total_slots or 0 for a in buildings),
            "available_building_slots": sum(a.available_slots or 0 for a in buildings),
            "available_vehicles": sum(1 for a in vehicles if a.status == "available"),
            "total_vehicles": len(vehicles),
        }
    }


