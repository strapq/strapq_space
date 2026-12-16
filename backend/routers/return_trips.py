# /app/backend/routers/return_trips.py
# Return trips — any driver vehicle (bikes, tricycles, cars, vans, trucks …). A driver heading back on a
# state corridor (e.g. Lagos → Kano) posts the date, optional time and price, and what they can carry.
# Senders browse open trips and book one with the same details as any delivery (items, photos, size,
# addresses). The booking becomes a Later order with a live offer to that driver only; the driver can
# accept or counter (same 2-counter negotiation).
#
#   Driver:  POST /api/driver/return-trips        GET /api/driver/return-trips
#            POST /api/driver/return-trips/{id}/close
#   Sender:  GET  /api/return-trips               POST /api/return-trips/{id}/book

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import Actor, as_actor, get_current_user, notify_user, require_permission
from models import User, Asset, OrderOffer, ReturnTrip
from schemas import OrderCreate
from services.money import money
from services.shipment_service import create_shipment
from services.vehicle_class import VEHICLE_LABELS
from services.rate_limit import rate_limit
from services import upfront as upfront_rules
from services.vehicle_public import public_vehicle

router = APIRouter(tags=["Return trips"])

CARGO_TYPES = {
    "non_perishable": "Non-perishable",
    "perishable": "Perishable (food, produce)",
    "flammable": "Flammable (gas, fuel, chemicals)",
    "fragile": "Fragile",
    "general": "General goods",
}
NO_VEHICLE = "Add your vehicle (Driver setup) before posting a return trip."


class ReturnTripIn(BaseModel):
    origin_city: Optional[str] = Field(None, max_length=100)
    origin_state: str = Field(..., min_length=2, max_length=100)
    destination_city: Optional[str] = Field(None, max_length=100)
    destination_state: str = Field(..., min_length=2, max_length=100)
    cargo_types: List[str] = Field(..., min_length=1, max_length=5)
    depart_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    depart_time: Optional[str] = Field(None, max_length=20)
    price: Optional[float] = Field(None, ge=500)
    capacity_note: Optional[str] = Field(None, max_length=255)
    upfront_percent: Optional[int] = Field(None, ge=0, le=100)   # % of the price paid before pickup


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _view(t: ReturnTrip, d: Optional[User] = None) -> dict:
    return {
        "id": t.id,
        "driver": {"id": d.id, "name": (d.full_name or "Driver").split()[0], "rating": d.rating or 0,
                   "total_trips": d.total_trips or 0, "trust_tier": d.trust_tier or "newbie"} if d else None,
        "vehicle_type": t.vehicle_type,
        "vehicle_label": VEHICLE_LABELS.get(t.vehicle_type, t.vehicle_type),
        "vehicle_wheels": t.vehicle_wheels,
        # public vehicle details (colour, plate, fuel, seats, truck body) from the driver's profile
        "vehicle": {**public_vehicle(d), "type": t.vehicle_type,
                    "label": VEHICLE_LABELS.get(t.vehicle_type, t.vehicle_type)} if d else None,
        "origin_city": t.origin_city, "origin_state": t.origin_state,
        "destination_city": t.destination_city, "destination_state": t.destination_state,
        "cargo_types": t.cargo_types or [],
        "depart_date": t.depart_date, "depart_time": t.depart_time,
        "price": float(t.price) if t.price is not None else None,
        "capacity_note": t.capacity_note,
        "upfront_percent": t.upfront_percent or 0,
        "status": t.status,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


async def _driver_vehicle(db: AsyncSession, user: User):
    """(vehicle_type, wheels, asset_id) of the driver's first available vehicle (any number of wheels), or None."""
    a = (await db.execute(select(Asset).where(and_(
        Asset.owner_id == user.id, Asset.status == "available")).order_by(Asset.created_at).limit(1))).scalars().first()
    if a:
        return a.asset_type, a.wheeler_type, a.id
    if user.vehicle_type:
        return user.vehicle_type, user.vehicle_wheels, None
    return None


# ── driver ──────────────────────────────────────────────────────────────────

@router.get("/api/driver/return-trips")
async def my_return_trips(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if user.active_role != "driver":
        raise HTTPException(status_code=403, detail="Drivers only")
    trips = (await db.execute(select(ReturnTrip).where(ReturnTrip.driver_id == user.id)
                              .order_by(ReturnTrip.created_at.desc()).limit(50))).scalars().all()
    vehicle = await _driver_vehicle(db, user)
    return {
        "eligible": vehicle is not None,
        "reason": None if vehicle else NO_VEHICLE,
        "cargo_options": [{"value": k, "label": v} for k, v in CARGO_TYPES.items()],
        "trips": [_view(t) for t in trips],
    }


@router.post("/api/driver/return-trips", dependencies=[Depends(rate_limit("return_trip_post", 10, 60))])
async def post_return_trip(body: ReturnTripIn, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    if user.active_role != "driver":
        raise HTTPException(status_code=403, detail="Drivers only")
    if user.verification_status != "verified" or not user.driver_onboarding_complete:
        raise HTTPException(status_code=403, detail="Finish your verification and vehicle setup first")
    vehicle = await _driver_vehicle(db, user)
    if not vehicle:
        raise HTTPException(status_code=403, detail=NO_VEHICLE)
    cargo = list(dict.fromkeys(c.strip().lower() for c in body.cargo_types))
    bad = [c for c in cargo if c not in CARGO_TYPES]
    if bad:
        raise HTTPException(status_code=422, detail=f"Unknown cargo type(s): {', '.join(bad)}")
    if body.depart_date < _today():
        raise HTTPException(status_code=422, detail="The departure date has passed")

    vtype, wheels, asset_id = vehicle
    trip = ReturnTrip(
        driver_id=user.id, asset_id=asset_id, vehicle_type=vtype, vehicle_wheels=wheels,
        origin_city=(body.origin_city or "").strip() or None, origin_state=body.origin_state.strip(),
        destination_city=(body.destination_city or "").strip() or None, destination_state=body.destination_state.strip(),
        cargo_types=cargo, depart_date=body.depart_date, depart_time=(body.depart_time or "").strip() or None,
        price=money(body.price) if body.price else None,
        capacity_note=(body.capacity_note or "").strip() or None, status="open",
        upfront_percent=upfront_rules.normalize(body.upfront_percent),
    )
    db.add(trip)
    await db.commit()
    await db.refresh(trip)
    return _view(trip, user)


@router.post("/api/driver/return-trips/{trip_id}/close")
async def close_return_trip(trip_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    trip = await db.get(ReturnTrip, trip_id)
    if not trip or trip.driver_id != user.id:
        raise HTTPException(status_code=404, detail="Return trip not found")
    trip.status = "closed"
    await db.commit()
    return _view(trip, user)


# ── sender ──────────────────────────────────────────────────────────────────

@router.get("/api/return-trips", dependencies=[Depends(rate_limit("return_trip_list", 60, 60))])
async def browse_return_trips(
    origin_state: Optional[str] = Query(None, max_length=100),
    destination_state: Optional[str] = Query(None, max_length=100),
    cargo_type: Optional[str] = Query(None, max_length=30),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = (select(ReturnTrip, User).join(User, User.id == ReturnTrip.driver_id)
         .where(and_(ReturnTrip.status == "open", ReturnTrip.depart_date >= _today())))
    if origin_state:
        q = q.where(func.lower(ReturnTrip.origin_state) == origin_state.strip().lower())
    if destination_state:
        q = q.where(func.lower(ReturnTrip.destination_state) == destination_state.strip().lower())
    rows = (await db.execute(q.order_by(ReturnTrip.depart_date.asc()).limit(100))).all()
    trips = [_view(t, d) for t, d in rows
             if d.id != user.id and (not cargo_type or cargo_type in (t.cargo_types or []))]
    return {"trips": trips, "cargo_options": [{"value": k, "label": v} for k, v in CARGO_TYPES.items()]}


@router.post("/api/return-trips/{trip_id}/book", dependencies=[Depends(rate_limit("order_create", 20, 60))])
async def book_return_trip(trip_id: str, order_data: OrderCreate,
                           actor: Actor = Depends(require_permission("orders:create")),
                           db: AsyncSession = Depends(get_db)):
    """Send my goods on this return trip: a Later order offered to this driver only."""
    trip = await db.get(ReturnTrip, trip_id)
    if not trip or trip.status != "open" or trip.depart_date < _today():
        raise HTTPException(status_code=404, detail="This return trip is no longer available")
    actor = as_actor(actor)
    if trip.driver_id == actor.owner.id:
        raise HTTPException(status_code=400, detail="You can't book your own return trip")

    order_data.order_type = "delivery"
    order_data.is_instant = False
    order_data.auto_dispatch = False
    order_data.preferred_date = order_data.preferred_date or trip.depart_date
    order_data.delivery_audience = "general"      # not on the board: return_trip_id hides it
    order_data.target_driver_ids = None
    order_data.return_trip_id = trip.id
    order_data.vehicle_type, order_data.vehicle_types = trip.vehicle_type, [trip.vehicle_type]
    if not (order_data.offered_price or order_data.delivery_fee) and trip.price:
        order_data.offered_price = float(trip.price)

    order, _ = await create_shipment(db, actor.owner, order_data, source="web", dispatch=False,
                                     meta=actor.audit_meta())
    now = datetime.now(timezone.utc)
    db.add(OrderOffer(order_id=order.id, driver_id=trip.driver_id, asset_id=trip.asset_id,
                      status="offered", rank=1, score=1.0, offered_at=now))
    order.status = "dispatched"
    order.job_offered_at = now
    order.upfront_percent = trip.upfront_percent       # the trip's condition is part of the booking
    await db.commit()

    first = ((actor.owner.full_name or actor.owner.business_name or "A sender").split() or ["A sender"])[0]
    await notify_user(trip.driver_id, "🛣️ Booking on your return trip",
                      f"{first} wants to send goods on your {trip.origin_state} → {trip.destination_state} trip "
                      f"({trip.depart_date}). Accept or send your price.", "/driver", db)
    return {"id": order.id, "tracking_code": order.tracking_code, "status": order.status,
            "delivery_fee": float(order.delivery_fee or 0), "return_trip_id": trip.id,
            "upfront_percent": trip.upfront_percent or 0,
            "upfront_amount": upfront_rules.amount(order.delivery_fee, trip.upfront_percent) or 0}
