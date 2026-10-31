# /app/backend/routers/v1/storage.py
# strapQ Public API v1 — Storage endpoints.
# Browse facilities, book storage slots, manage bookings.
# Wraps: Asset (storage types) + StorageBooking + marketplace logic.

from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Asset, StorageBooking, Order
from dependencies import generate_tracking_code
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error, paginated_list
from services.money import money, D

router = APIRouter(prefix="/v1", tags=["Storage"])

STORAGE_TYPES = {"warehouse", "dark_store", "cold_storage", "fulfillment_centre", "mini_storage"}


# ── Helpers ──

def _facility_to_dict(a: Asset) -> dict:
    return {
        "id": a.id,
        "name": a.name,
        "type": a.asset_type,
        "address": a.address,
        "city": a.city,
        "state": a.state,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "total_slots": a.total_slots,
        "available_slots": a.available_slots,
        "occupancy_pct": a.occupancy_pct,
        "price_per_slot": a.price_per_slot,
        "price_per_day": a.price_per_day,
        "features": a.features or [],
        "temperature": a.temperature,
        "vetting_status": a.vetting_status,
        "vetting_score": a.vetting_score,
        "status": a.status,
    }


def _booking_to_dict(b: StorageBooking) -> dict:
    return {
        "id": b.id,
        "asset_id": b.asset_id,
        "order_id": b.order_id,
        "slots_booked": b.slots_booked,
        "start_date": b.start_date.isoformat() if b.start_date else None,
        "end_date": b.end_date.isoformat() if b.end_date else None,
        "storage_category": b.storage_category,
        "perishable_type": b.perishable_type,
        "reference_text": b.reference_text,
        "status": b.status,
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


# ── Schemas ──

class BookStorageRequest(BaseModel):
    facility_id: str
    slots_needed: int = 1
    start_date: str                   # ISO datetime "2026-10-05T00:00:00Z"
    duration_days: int = 1
    storage_category: str = "non_agricultural"   # agricultural | non_agricultural
    perishable_type: str = "non_perishable"      # perishable | non_perishable
    notes: Optional[str] = None
    metadata: Optional[dict] = None


# ── Endpoints ──

@router.get("/storage/facilities", summary="Browse storage facilities")
async def list_facilities(
    auth: V1AuthContext = Depends(require_scopes("storage:read")),
    db: AsyncSession = Depends(get_db),
    city: Optional[str] = Query(None, description="Filter by city"),
    state: Optional[str] = Query(None, description="Filter by state"),
    type: Optional[str] = Query(None, description="Filter by asset type (warehouse, cold_storage, etc.)"),
    storage_category: Optional[str] = Query(None, description="agricultural | non_agricultural"),
    perishable_type: Optional[str] = Query(None, description="perishable | non_perishable"),
    min_slots: int = Query(1, ge=1, description="Minimum available slots"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """
    Browse available storage facilities (warehouses, cold stores, dark stores, fulfilment centres).

    Facilities are filtered by vetting status — only vetted assets are shown.
    Results are sorted by available capacity (most available first).
    """

    query = select(Asset).where(and_(
        Asset.status == "available",
        Asset.asset_type.in_(STORAGE_TYPES),
        Asset.vetting_status.in_(["virtually_vetted", "inspected"]),
        Asset.available_slots >= min_slots,
    ))

    if city:
        query = query.where(Asset.city.ilike(f"%{city}%"))
    if state:
        query = query.where(Asset.state.ilike(f"%{state}%"))
    if type:
        query = query.where(Asset.asset_type == type)
    if storage_category:
        query = query.where(Asset.storage_category == storage_category)
    if perishable_type:
        query = query.where(Asset.perishable_type == perishable_type)

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # Fetch page
    result = await db.execute(
        query
        .order_by(Asset.available_slots.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    assets = result.scalars().all()

    return paginated_list(
        [_facility_to_dict(a) for a in assets],
        total, page, per_page,
    )


@router.get("/storage/facilities/{facility_id}", summary="Get facility details")
async def get_facility(
    facility_id: str,
    auth: V1AuthContext = Depends(require_scopes("storage:read")),
    db: AsyncSession = Depends(get_db),
):
    """Get detailed information about a single storage facility including capacity and pricing."""

    result = await db.execute(
        select(Asset).where(and_(
            Asset.id == facility_id,
            Asset.asset_type.in_(STORAGE_TYPES),
        ))
    )
    asset = result.scalar_one_or_none()

    if not asset:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Facility not found"))

    return success(_facility_to_dict(asset))


@router.post("/storage/bookings", summary="Book storage slots")
async def create_booking(
    data: BookStorageRequest,
    auth: V1AuthContext = Depends(require_scopes("storage:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Book storage slots at a facility.

    Creates an internal storage Order and a StorageBooking record.
    The `metadata` field is pass-through — it's returned in responses and webhook payloads.
    """

    # Verify facility exists and has capacity
    result = await db.execute(
        select(Asset).where(and_(
            Asset.id == data.facility_id,
            Asset.asset_type.in_(STORAGE_TYPES),
            Asset.status == "available",
        ))
    )
    asset = result.scalar_one_or_none()

    if not asset:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Facility not found or unavailable"))

    if (asset.available_slots or 0) < data.slots_needed:
        raise HTTPException(
            status_code=400,
            detail=error(
                "INSUFFICIENT_CAPACITY",
                f"Facility has {asset.available_slots} slots available, you requested {data.slots_needed}",
                details={"available": asset.available_slots, "requested": data.slots_needed},
            ),
        )

    # Parse start date
    try:
        start_dt = datetime.fromisoformat(data.start_date.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        start_dt = datetime.now(timezone.utc)

    end_dt = start_dt + timedelta(days=data.duration_days)

    # Calculate price
    per_slot = asset.price_per_slot or 0
    per_day = asset.price_per_day or 0
    total_price = money((D(per_slot) * data.slots_needed * data.duration_days) or (D(per_day) * data.duration_days))

    # Create the Order (storage type)
    tracking_code = generate_tracking_code()
    order = Order(
        merchant_id=auth.user_id,
        order_type="storage",
        tracking_code=tracking_code,
        asset_id=data.facility_id,
        slots_booked=data.slots_needed,
        storage_duration_days=data.duration_days,
        total_price=total_price,
        delivery_fee=total_price,
        pickup_city=asset.city,
        pickup_state=asset.state,
        pickup_address=asset.address,
        notes=data.notes,
        status="confirmed",
        timeline_events=[{
            "status": "confirmed",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": "api_v1",
            "note": "Storage booking created via API",
        }],
    )
    db.add(order)
    await db.flush()

    # Create StorageBooking
    booking = StorageBooking(
        asset_id=data.facility_id,
        order_id=order.id,
        merchant_id=auth.user_id,
        slots_booked=data.slots_needed,
        start_date=start_dt,
        end_date=end_dt,
        storage_category=data.storage_category,
        perishable_type=data.perishable_type,
        status="active",
    )
    db.add(booking)

    # Update facility availability
    asset.available_slots = max(0, (asset.available_slots or 0) - data.slots_needed)
    if asset.total_slots and asset.total_slots > 0:
        asset.occupancy_pct = round(
            ((asset.total_slots - asset.available_slots) / asset.total_slots) * 100, 1
        )

    await db.commit()
    await db.refresh(booking)

    return success({
        **_booking_to_dict(booking),
        "tracking_code": tracking_code,
        "facility_name": asset.name,
        "total_price": total_price,
        "currency": "NGN",
        "metadata": data.metadata,
    })


@router.get("/storage/bookings", summary="List your storage bookings")
async def list_bookings(
    auth: V1AuthContext = Depends(require_scopes("storage:read")),
    db: AsyncSession = Depends(get_db),
    status: Optional[str] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """List all your storage bookings, with pagination and optional status filter."""

    query = select(StorageBooking).where(StorageBooking.merchant_id == auth.user_id)

    if status:
        query = query.where(StorageBooking.status == status)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(
        query
        .order_by(StorageBooking.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    bookings = result.scalars().all()

    return paginated_list(
        [_booking_to_dict(b) for b in bookings],
        total, page, per_page,
    )


@router.get("/storage/bookings/{booking_id}", summary="Get booking details")
async def get_booking(
    booking_id: str,
    auth: V1AuthContext = Depends(require_scopes("storage:read")),
    db: AsyncSession = Depends(get_db),
):
    """Get details of a single storage booking."""

    result = await db.execute(
        select(StorageBooking).where(and_(
            StorageBooking.id == booking_id,
            StorageBooking.merchant_id == auth.user_id,
        ))
    )
    booking = result.scalar_one_or_none()

    if not booking:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Booking not found"))

    return success(_booking_to_dict(booking))


@router.post("/storage/bookings/{booking_id}/cancel", summary="Cancel a storage booking")
async def cancel_booking(
    booking_id: str,
    auth: V1AuthContext = Depends(require_scopes("storage:write")),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a storage booking. Releases the reserved slots back to the facility."""

    result = await db.execute(
        select(StorageBooking).where(and_(
            StorageBooking.id == booking_id,
            StorageBooking.merchant_id == auth.user_id,
        ))
    )
    booking = result.scalar_one_or_none()

    if not booking:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Booking not found"))

    if booking.status == "cancelled":
        raise HTTPException(status_code=409, detail=error("ALREADY_CANCELLED", "This booking is already cancelled"))

    # Release slots back
    asset_result = await db.execute(select(Asset).where(Asset.id == booking.asset_id))
    asset = asset_result.scalar_one_or_none()

    if asset:
        asset.available_slots = (asset.available_slots or 0) + booking.slots_booked
        if asset.total_slots and asset.total_slots > 0:
            asset.occupancy_pct = round(
                ((asset.total_slots - asset.available_slots) / asset.total_slots) * 100, 1
            )

    booking.status = "cancelled"
    await db.commit()

    return success({"id": booking.id, "status": "cancelled"})
