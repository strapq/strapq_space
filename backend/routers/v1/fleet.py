# /app/backend/routers/v1/fleet.py
# strapQ Public API v1 — Fleet management endpoints.
# Register vehicles, list drivers, manage route schedules.
# Wraps: Asset (vehicle types) + User (drivers) + DeliverySchedule + ScheduleBooking.

from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Asset, User, DeliverySchedule, ScheduleBooking, Order
from services import fms
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error, paginated_list

from services.vehicle_class import VEHICLE_TYPES as ALL_VEHICLE_TYPES, normalize_vehicle_spec, size_label, SIZE_ORDER

router = APIRouter(prefix="/v1", tags=["Fleet"])


VEHICLE_TYPES = set(ALL_VEHICLE_TYPES)


# ── Helpers ──

def _vehicle_to_dict(a: Asset) -> dict:
    return {
        "id": a.id,
        "name": a.name,
        "type": a.asset_type,
        "size_class": a.size_class,
        "size_label": size_label(a.size_class),
        "wheels": a.wheeler_type,
        "seats": a.seat_count,
        "plate_number": a.registration_number,
        "city": a.city,
        "state": a.state,
        "status": a.status,
        "vetting_status": a.vetting_status,
        "total_slots": a.total_slots,
        "available_slots": a.available_slots,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _schedule_to_dict(s: DeliverySchedule) -> dict:
    return {
        "id": s.id,
        "route_name": s.route_name,
        "origin_city": s.origin_city,
        "origin_state": s.origin_state,
        "destination_city": s.destination_city,
        "destination_state": s.destination_state,
        "schedule_type": s.schedule_type,
        "departure_time": s.departure_time,
        "estimated_arrival": s.estimated_arrival,
        "days_of_week": s.days_of_week or [],
        "one_time_date": s.one_time_date.isoformat() if s.one_time_date else None,
        "total_slots": s.total_slots,
        "price_per_slot": s.price_per_slot,
        "vehicle_type": s.vehicle_type,
        "is_active": s.is_active,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


# ── Schemas ──

class RegisterVehicleRequest(BaseModel):
    name: str                              # e.g. "Toyota Hilux — AB-123-XY"
    type: str = "van"                      # bicycle, bike, motorcycle, tricycle, car, minivan, van, bus, truck, ...
    size_class: Optional[str] = None       # micro | mini | medium | large | x_large | xx_large
    wheels: Optional[int] = None           # 2, 3, 4, 6, 10, 12, 14, 18, 22 — decides size_class
    seats: Optional[int] = None            # required for type=bus
    plate_number: Optional[str] = None
    city: str
    state: str
    total_slots: int = 1                   # Cargo capacity in slots


class CreateScheduleRequest(BaseModel):
    route_name: str                        # e.g. "Lagos → Ibadan Express"
    origin_city: str
    origin_state: str
    destination_city: str
    destination_state: str
    schedule_type: str = "recurring"       # one_time | recurring
    departure_time: str                    # "08:00"
    estimated_arrival: Optional[str] = None
    days_of_week: Optional[List[int]] = None  # [1,3,5] = Mon/Wed/Fri
    one_time_date: Optional[str] = None    # For one_time schedules
    total_slots: int = 20
    price_per_slot: float = 0
    vehicle_type: Optional[str] = None


# ── Vehicle Endpoints ──

@router.get("/fleet/vehicles", summary="List your vehicles")
async def list_vehicles(
    auth: V1AuthContext = Depends(require_scopes("fleet:read")),
    db: AsyncSession = Depends(get_db),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """List all vehicles registered under your account."""

    query = select(Asset).where(and_(
        Asset.owner_id == auth.user_id,
        Asset.asset_type.in_(VEHICLE_TYPES),
    ))

    if status:
        query = query.where(Asset.status == status)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(
        query
        .order_by(Asset.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    vehicles = result.scalars().all()

    return paginated_list(
        [_vehicle_to_dict(v) for v in vehicles],
        total, page, per_page,
    )


@router.post("/fleet/vehicles", summary="Register a vehicle")
async def register_vehicle(
    data: RegisterVehicleRequest,
    auth: V1AuthContext = Depends(require_scopes("fleet:write")),
    db: AsyncSession = Depends(get_db),
):
    """Register a new vehicle in your fleet."""

    if data.type not in VEHICLE_TYPES:
        raise HTTPException(
            status_code=422,
            detail=error(
                "VALIDATION_ERROR",
                f"Invalid vehicle type '{data.type}'. Must be one of: {', '.join(sorted(VEHICLE_TYPES))}",
            ),
        )

    try:
        spec = normalize_vehicle_spec(data.type, data.size_class, data.wheels, data.seats)
    except ValueError as e:
        raise HTTPException(
            status_code=422,
            detail=error("VALIDATION_ERROR", str(e), {"size_classes": SIZE_ORDER}),
        )

    vehicle = Asset(
        owner_id=auth.user_id,
        name=data.name,
        asset_type=data.type,
        size_class=spec["size_class"],
        wheeler_type=spec["wheels"],
        seat_count=spec["seats"],
        registration_number=data.plate_number,
        city=data.city,
        state=data.state,
        total_slots=data.total_slots,
        available_slots=data.total_slots,
        status="available",
    )

    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)

    return success(_vehicle_to_dict(vehicle))


# ── Driver Endpoints ──

@router.get("/fleet/drivers", summary="List drivers in your fleet")
async def list_drivers(
    auth: V1AuthContext = Depends(require_scopes("fleet:read")),
    db: AsyncSession = Depends(get_db),
    status: Optional[str] = Query(None, description="online | busy | away | offline"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """
    List the drivers who work for your company — app drivers you invited and
    drivers synced from your fleet system (with their `external_id`).
    """
    query = select(User).where(User.company_id == auth.user_id)
    if status:
        query = query.where(User.driver_status == status)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(
        query
        .order_by(User.full_name.asc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    drivers = result.scalars().all()
    return paginated_list([fms.driver_view(d) for d in drivers], total, page, per_page)


class UpsertDriverRequest(BaseModel):
    name: Optional[str] = None             # required when creating
    phone: Optional[str] = None            # links an existing app driver with this number
    vehicle_type: Optional[str] = None     # bike, tricycle, car, van, truck, ...
    vehicle_plate: Optional[str] = None
    vehicle_make: Optional[str] = None
    vehicle_model: Optional[str] = None
    max_active_orders: Optional[int] = Field(None, ge=1, le=5)
    active: Optional[bool] = None          # false → marked offline


@router.put("/fleet/drivers/{external_id}", summary="Create or update a driver from your fleet system")
async def upsert_driver(
    external_id: str,
    data: UpsertDriverRequest,
    auth: V1AuthContext = Depends(require_scopes("fleet:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Sync a driver by **your** ID. New drivers don't need the strapQ app — you dispatch
    them through `/v1/dispatch`. If one of your invited app drivers has the same phone
    number, they are linked to this ID instead of being duplicated.
    """
    company = await db.get(User, auth.user_id)
    if not company:
        raise HTTPException(status_code=401, detail=error("INVALID_API_KEY", "Key owner not found"))
    driver, action = await fms.upsert_external_driver(db, company, external_id, data.model_dump())
    await db.commit()
    await db.refresh(driver)
    return success({**fms.driver_view(driver), "action": action})


class DriverLocation(BaseModel):
    external_id: str
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    status: Optional[str] = None           # online | busy | away | offline
    at: Optional[datetime] = None          # when the fix was taken (default: now)


class LocationsRequest(BaseModel):
    locations: List[DriverLocation] = Field(..., max_length=500)


@router.post("/fleet/drivers/locations", summary="Bulk GPS update for your drivers")
async def update_driver_locations(
    data: LocationsRequest,
    auth: V1AuthContext = Depends(require_scopes("fleet:write")),
    db: AsyncSession = Depends(get_db),
):
    """Up to 500 positions per call. Unknown IDs are reported back, not created."""
    ids = list({loc.external_id for loc in data.locations})
    rows = (await db.execute(
        select(User).where(and_(User.company_id == auth.user_id, User.external_id.in_(ids)))
    )).scalars().all()
    by_ext = {u.external_id: u for u in rows}
    now = datetime.now(timezone.utc)
    updated, unknown = 0, []
    for loc in data.locations:
        d = by_ext.get(loc.external_id)
        if not d:
            unknown.append(loc.external_id)
            continue
        at = loc.at or now
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        prev = d.last_location_at
        if prev is not None and prev.tzinfo is None:
            prev = prev.replace(tzinfo=timezone.utc)
        if prev and at < prev:
            continue                       # older fix than what we have
        d.current_lat, d.current_lng, d.last_location_at = loc.lat, loc.lng, min(at, now)
        if loc.status in fms.DRIVER_STATUSES:
            d.driver_status = loc.status
        updated += 1
    await db.commit()
    return success({"updated": updated, "unknown": sorted(set(unknown))})


# ── Schedule Endpoints ──

@router.get("/fleet/schedules", summary="List route schedules")
async def list_schedules(
    auth: V1AuthContext = Depends(require_scopes("fleet:read")),
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """List all delivery route schedules created by your account."""

    query = select(DeliverySchedule).where(DeliverySchedule.provider_id == auth.user_id)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(
        query
        .order_by(DeliverySchedule.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    schedules = result.scalars().all()

    return paginated_list(
        [_schedule_to_dict(s) for s in schedules],
        total, page, per_page,
    )


@router.post("/fleet/schedules", summary="Create a route schedule")
async def create_schedule(
    data: CreateScheduleRequest,
    auth: V1AuthContext = Depends(require_scopes("fleet:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a delivery route schedule.

    Users can browse your schedules and book slots for specific departure dates.
    Use `schedule_type: "recurring"` with `days_of_week` for regular routes,
    or `schedule_type: "one_time"` with `one_time_date` for special departures.
    """

    schedule = DeliverySchedule(
        provider_id=auth.user_id,
        route_name=data.route_name,
        origin_city=data.origin_city,
        origin_state=data.origin_state,
        destination_city=data.destination_city,
        destination_state=data.destination_state,
        schedule_type=data.schedule_type,
        departure_time=data.departure_time,
        estimated_arrival=data.estimated_arrival,
        days_of_week=data.days_of_week or [],
        total_slots=data.total_slots,
        price_per_slot=data.price_per_slot,
        vehicle_type=data.vehicle_type,
        is_active=True,
    )

    # Handle one_time_date
    if data.schedule_type == "one_time" and data.one_time_date:
        from datetime import date as date_type
        try:
            schedule.one_time_date = date_type.fromisoformat(data.one_time_date)
        except ValueError:
            raise HTTPException(
                status_code=422,
                detail=error("VALIDATION_ERROR", "one_time_date must be in ISO format (YYYY-MM-DD)"),
            )

    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)

    return success(_schedule_to_dict(schedule))
