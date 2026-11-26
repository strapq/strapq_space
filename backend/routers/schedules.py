# /app/backend/routers/schedules.py
# Auto-extracted from server.py — Schedules endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
import logging
from services.money import money, D, add, sub, pct
from services.ledger import lock_user
from services.commission import COMMISSION_RATE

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


router = APIRouter(tags=['Schedules'])

# ==================== DELIVERY SCHEDULES (Business Logistics) ====================

from datetime import date as date_type
from services.coverage import normalize_state, resolve_state
from services.vehicle_class import VEHICLE_TYPES


def _clean_schedule(body: ScheduleCreateRequest) -> dict:
    """Validate a create/update body and return column values."""
    stype = body.schedule_type or "recurring"
    if stype not in ("recurring", "one_time"):
        raise HTTPException(status_code=400, detail="schedule_type must be 'recurring' or 'one_time'")
    days = sorted({int(d) for d in (body.days_of_week or [])})
    one_time_date = None
    if stype == "recurring":
        if not days or any(d < 1 or d > 7 for d in days):
            raise HTTPException(status_code=400, detail="Pick at least one day (1=Mon … 7=Sun)")
    else:
        if not body.one_time_date:
            raise HTTPException(status_code=400, detail="one_time_date is required for a one-time trip")
        try:
            one_time_date = date_type.fromisoformat(body.one_time_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="one_time_date must be YYYY-MM-DD")
        days = []
    vtype = (body.vehicle_type or "").strip().lower() or None
    if vtype and vtype not in VEHICLE_TYPES:
        raise HTTPException(status_code=400, detail=f"Unknown vehicle type '{vtype}'")
    if (body.total_slots or 0) < 1:
        raise HTTPException(status_code=400, detail="total_slots must be at least 1")
    if (body.price_per_slot or 0) < 0:
        raise HTTPException(status_code=400, detail="price_per_slot can't be negative")
    return dict(
        route_name=body.route_name.strip(),
        origin_city=body.origin_city.strip(),
        origin_state=normalize_state(body.origin_state) or body.origin_state.strip(),
        origin_address=body.origin_address,
        destination_city=body.destination_city.strip(),
        destination_state=normalize_state(body.destination_state) or body.destination_state.strip(),
        destination_address=body.destination_address,
        schedule_type=stype,
        departure_time=body.departure_time.strip(),
        estimated_arrival=body.estimated_arrival,
        days_of_week=days,
        one_time_date=one_time_date,
        total_slots=body.total_slots,
        price_per_slot=body.price_per_slot or 0,
        vehicle_type=vtype,
    )


def _today():
    """Today in Lagos (WAT = UTC+1, no DST) — departures are local dates."""
    return (datetime.now(timezone.utc) + timedelta(hours=1)).date()


def runs_on(s: DeliverySchedule, day) -> bool:
    """Does this schedule depart on `day`?"""
    if s.schedule_type == "one_time":
        return s.one_time_date == day
    return day.isoweekday() in (s.days_of_week or [])


def next_departure(s: DeliverySchedule, from_day=None):
    """Next departure date on/after from_day (today by default), or None."""
    from_day = from_day or _today()
    if s.schedule_type == "one_time":
        return s.one_time_date if s.one_time_date and s.one_time_date >= from_day else None
    for i in range(7):
        d = from_day + timedelta(days=i)
        if runs_on(s, d):
            return d
    return None


def _place_matches(query: str, city: str, state: str) -> bool:
    """'Lagos' matches city Lagos, any city in Lagos State, or state Lagos."""
    q = query.strip().lower()
    if q == (city or "").strip().lower():
        return True
    qs = resolve_state(query, query)
    return bool(qs) and qs == resolve_state(state, city)


async def _seats_left(db: AsyncSession, s: DeliverySchedule, day) -> int:
    booked = (await db.execute(
        select(func.coalesce(func.sum(ScheduleBooking.slots_booked), 0))
        .where(and_(
            ScheduleBooking.schedule_id == s.id,
            ScheduleBooking.departure_date == day,
            ScheduleBooking.status != "cancelled"
        ))
    )).scalar() or 0
    return max(0, (s.total_slots or 0) - int(booked))


@router.post("/api/schedules")
async def create_schedule(
    body: ScheduleCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Provider creates a delivery schedule."""
    if user.active_role != "provider":
        raise HTTPException(status_code=403, detail="Only providers can create schedules")
    
    schedule = DeliverySchedule(provider_id=user.id, is_active=True, **_clean_schedule(body))
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    
    return {
        "message": "Schedule created",
        "schedule": _serialize_schedule(schedule, user)
    }


def _serialize_schedule(s: DeliverySchedule, provider: User = None) -> dict:
    """Serialize a schedule for API response."""
    return {
        "id": s.id,
        "provider_id": s.provider_id,
        "provider_name": provider.business_name if provider else None,
        "provider_slug": provider.business_slug if provider else None,
        "route_name": s.route_name,
        "origin_city": s.origin_city,
        "origin_state": s.origin_state,
        "origin_address": s.origin_address,
        "destination_city": s.destination_city,
        "destination_state": s.destination_state,
        "destination_address": s.destination_address,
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


@router.get("/api/schedules")
async def list_schedules(
    origin: Optional[str] = None,
    destination: Optional[str] = None,
    date: Optional[str] = None,
    vehicle_type: Optional[str] = None,
    provider_id: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
):
    """
    Browse active delivery schedules (public, no auth required).

    origin/destination match a city or a whole state ("Lagos" finds Ikeja runs).
    With `date`, only schedules departing that day are returned; otherwise each
    schedule carries its next departure. Past one-time trips are hidden.
    """
    query = select(DeliverySchedule).where(DeliverySchedule.is_active == True)
    if vehicle_type:
        query = query.where(func.lower(DeliverySchedule.vehicle_type) == vehicle_type.lower().strip())
    if provider_id:
        query = query.where(DeliverySchedule.provider_id == provider_id)
    result = await db.execute(query.order_by(DeliverySchedule.created_at.desc()))
    schedules = result.scalars().all()

    try:
        filter_date = date_type.fromisoformat(date) if date else None
    except ValueError:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")

    matched = []
    for s in schedules:
        if origin and not _place_matches(origin, s.origin_city, s.origin_state):
            continue
        if destination and not _place_matches(destination, s.destination_city, s.destination_state):
            continue
        if filter_date and not runs_on(s, filter_date):
            continue
        departs = filter_date or next_departure(s)
        if departs is None:
            continue   # one-time trip already gone / recurring with no days
        matched.append((s, departs))

    total = len(matched)
    page_items = matched[(page - 1) * limit: page * limit]

    # Fetch provider info for each schedule
    provider_ids = list(set(s.provider_id for s, _ in page_items))
    providers = {}
    if provider_ids:
        prov_result = await db.execute(select(User).where(User.id.in_(provider_ids)))
        for p in prov_result.scalars().all():
            providers[p.id] = p

    items = []
    for s, departs in page_items:
        data = _serialize_schedule(s, providers.get(s.provider_id))
        data["next_departure"] = departs.isoformat()
        data["available_slots"] = await _seats_left(db, s, departs)
        if filter_date:
            data["query_date"] = filter_date.isoformat()
        items.append(data)

    return {"schedules": items, "page": page, "limit": limit, "total": total}


@router.get("/api/schedules/my")
async def my_schedules(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Provider's own schedules."""
    if user.active_role != "provider":
        raise HTTPException(status_code=403, detail="Only providers can view their schedules")
    
    result = await db.execute(
        select(DeliverySchedule)
        .where(DeliverySchedule.provider_id == user.id)
        .order_by(DeliverySchedule.created_at.desc())
    )
    schedules = result.scalars().all()
    
    items = []
    for s in schedules:
        data = _serialize_schedule(s, user)
        
        # Count total bookings per schedule
        booking_result = await db.execute(
            select(func.count(ScheduleBooking.id))
            .where(and_(
                ScheduleBooking.schedule_id == s.id,
                ScheduleBooking.status != "cancelled"
            ))
        )
        data["total_bookings"] = booking_result.scalar() or 0
        items.append(data)
    
    return {"schedules": items}


@router.get("/api/schedules/{schedule_id}")
async def get_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get schedule details with available slots."""
    schedule = await db.get(DeliverySchedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # Get provider info
    prov_result = await db.execute(select(User).where(User.id == schedule.provider_id))
    provider = prov_result.scalar_one_or_none()
    
    data = _serialize_schedule(schedule, provider)
    
    # Get bookings grouped by date
    booking_result = await db.execute(
        select(
            ScheduleBooking.departure_date,
            func.sum(ScheduleBooking.slots_booked)
        )
        .where(and_(
            ScheduleBooking.schedule_id == schedule_id,
            ScheduleBooking.status != "cancelled"
        ))
        .group_by(ScheduleBooking.departure_date)
    )
    booked_by_date = {str(row[0]): int(row[1]) for row in booking_result.all()}
    data["booked_by_date"] = booked_by_date
    
    return data


@router.put("/api/schedules/{schedule_id}")
async def update_schedule(
    schedule_id: str,
    body: ScheduleCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Provider updates their schedule."""
    schedule = await db.get(DeliverySchedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if schedule.provider_id != user.id:
        raise HTTPException(status_code=403, detail="You can only update your own schedules")
    
    await db.execute(
        update(DeliverySchedule).where(DeliverySchedule.id == schedule_id).values(**_clean_schedule(body))
    )
    await db.commit()
    
    return {"message": "Schedule updated"}


@router.delete("/api/schedules/{schedule_id}")
async def deactivate_schedule(
    schedule_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Provider deactivates a schedule (soft delete)."""
    schedule = await db.get(DeliverySchedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if schedule.provider_id != user.id:
        raise HTTPException(status_code=403, detail="You can only deactivate your own schedules")
    
    await db.execute(
        update(DeliverySchedule).where(DeliverySchedule.id == schedule_id).values(is_active=False)
    )
    # Upcoming paid bookings on a withdrawn schedule are refunded in full
    upcoming = (await db.execute(
        select(ScheduleBooking).where(and_(
            ScheduleBooking.schedule_id == schedule_id,
            ScheduleBooking.status == "confirmed",
            ScheduleBooking.departure_date >= _today(),
        ))
    )).scalars().all()
    for b in upcoming:
        await _refund_booking(db, b, f"{schedule.route_name} was withdrawn by the carrier")
    await db.commit()
    for b in upcoming:
        await _notify(db, b.user_id, "Schedule cancelled — refunded",
                      f"{schedule.route_name} on {b.departure_date} was withdrawn. ₦{b.total_price:,.0f} is back in your wallet.")
    
    return {"message": "Schedule deactivated", "refunded_bookings": len(upcoming)}


# ── Booking money: held by strapQ, released to the carrier on delivery ──

def _ref(booking_id: str) -> str:
    return f"sched:{booking_id}"


async def _notify(db, user_id, title, body, link="/schedules"):
    try:
        await notify_user(user_id, title, body, link, db)
    except Exception as e:   # notification is best-effort
        logger.warning(f"schedule notify failed: {e}")


async def _refund_booking(db: AsyncSession, booking: ScheduleBooking, reason: str) -> float:
    """Cancel + refund the buyer in full (idempotent via ledger reference). Caller commits."""
    booking.status = "cancelled"
    amount = money(booking.total_price or 0)
    if amount <= 0:
        return 0.0
    exists = (await db.execute(select(WalletTransaction.id).where(and_(
        WalletTransaction.reference == _ref(booking.id),
        WalletTransaction.transaction_type == "schedule_refund",
    )))).scalar_one_or_none()
    if exists:
        return 0.0
    buyer = await lock_user(db, booking.user_id)
    before = buyer.wallet_balance or 0
    buyer.wallet_balance = add(before, amount)
    db.add(WalletTransaction(
        user_id=buyer.id, transaction_type="schedule_refund", amount=amount,
        balance_before=before, balance_after=buyer.wallet_balance,
        description=f"Refund: {reason}", reference=_ref(booking.id),
    ))
    return amount


@router.post("/api/schedules/{schedule_id}/book")
async def book_schedule(
    schedule_id: str,
    body: ScheduleBookRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Book slots on a specific departure date of a schedule."""
    schedule = await db.get(DeliverySchedule, schedule_id)
    if not schedule or not schedule.is_active:
        raise HTTPException(status_code=404, detail="Schedule not found or inactive")
    
    if schedule.provider_id == user.id:
        raise HTTPException(status_code=400, detail="You can't book your own schedule")
    if body.slots_booked < 1:
        raise HTTPException(status_code=400, detail="Book at least 1 slot")
    
    try:
        departure_date = date_type.fromisoformat(body.departure_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="departure_date must be YYYY-MM-DD")
    if departure_date < _today():
        raise HTTPException(status_code=400, detail="That departure date has passed")
    if not runs_on(schedule, departure_date):
        nxt = next_departure(schedule)
        hint = f" Next departure: {nxt.isoformat()}." if nxt else ""
        raise HTTPException(status_code=400, detail=f"This schedule doesn't depart on {departure_date}.{hint}")
    
    # Check available slots
    available = await _seats_left(db, schedule, departure_date)
    
    if body.slots_booked > available:
        raise HTTPException(
            status_code=400,
            detail=f"Only {available} slots available on {departure_date}. Requested: {body.slots_booked}"
        )
    
    total_price = money(body.slots_booked * D(schedule.price_per_slot))
    
    # Pay from wallet up front; strapQ holds it until the carrier delivers
    buyer = await lock_user(db, user.id)
    if total_price > 0 and (buyer.wallet_balance or 0) < total_price:
        raise HTTPException(
            status_code=402,
            detail=f"Top up your wallet: this booking costs ₦{total_price:,.0f}, "
                   f"your balance is ₦{(buyer.wallet_balance or 0):,.0f}",
        )
    
    booking = ScheduleBooking(
        schedule_id=schedule_id,
        user_id=user.id,
        slots_booked=body.slots_booked,
        departure_date=departure_date,
        package_description=body.package_description,
        recipient_name=body.recipient_name,
        recipient_phone=body.recipient_phone,
        pickup_address=body.pickup_address,
        total_price=total_price,
        status="confirmed",
    )
    db.add(booking)
    await db.flush()
    if total_price > 0:
        before = buyer.wallet_balance or 0
        buyer.wallet_balance = sub(before, total_price)
        db.add(WalletTransaction(
            user_id=buyer.id, transaction_type="schedule_booking", amount=-total_price,
            balance_before=before, balance_after=buyer.wallet_balance,
            description=f"{booking.slots_booked} slot(s) on {schedule.route_name} · {departure_date}",
            reference=_ref(booking.id),
        ))
    await db.commit()
    await db.refresh(booking)
    
    await _notify(
        db, schedule.provider_id, "New schedule booking",
        f"{booking.slots_booked} slot(s) on {schedule.route_name} for {departure_date.isoformat()}",
        "/schedules/manage",
    )
    
    return {
        "message": "Booking confirmed",
        "wallet_balance": buyer.wallet_balance,
        "booking": {
            "id": booking.id,
            "schedule_id": schedule_id,
            "route_name": schedule.route_name,
            "departure_date": departure_date.isoformat(),
            "departure_time": schedule.departure_time,
            "slots_booked": booking.slots_booked,
            "total_price": total_price,
            "status": booking.status,
        }
    }


@router.get("/api/schedule-bookings/my")
async def my_schedule_bookings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get current user's schedule bookings."""
    result = await db.execute(
        select(ScheduleBooking)
        .where(and_(ScheduleBooking.user_id == user.id, ScheduleBooking.status != "cancelled"))
        .order_by(ScheduleBooking.departure_date.desc())
    )
    bookings = result.scalars().all()
    
    # Fetch schedule info for each booking
    schedule_ids = list(set(b.schedule_id for b in bookings))
    schedules = {}
    if schedule_ids:
        sched_result = await db.execute(select(DeliverySchedule).where(DeliverySchedule.id.in_(schedule_ids)))
        for s in sched_result.scalars().all():
            schedules[s.id] = s
    
    items = []
    for b in bookings:
        s = schedules.get(b.schedule_id)
        items.append({
            "id": b.id,
            "schedule_id": b.schedule_id,
            "route_name": s.route_name if s else None,
            "origin_city": s.origin_city if s else None,
            "destination_city": s.destination_city if s else None,
            "departure_date": b.departure_date.isoformat(),
            "departure_time": s.departure_time if s else None,
            "slots_booked": b.slots_booked,
            "total_price": b.total_price,
            "package_description": b.package_description,
            "recipient_name": b.recipient_name,
            "recipient_phone": b.recipient_phone,
            "status": b.status,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        })
    
    return {"bookings": items}


@router.put("/api/schedule-bookings/{booking_id}/cancel")
async def cancel_schedule_booking(
    booking_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Buyer cancels before departure → full refund to wallet."""
    booking = await db.get(ScheduleBooking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.user_id != user.id:
        raise HTTPException(status_code=403, detail="You can only cancel your own bookings")
    if booking.status != "confirmed":
        raise HTTPException(status_code=400, detail="Only confirmed bookings can be cancelled")
    if booking.departure_date < _today():
        raise HTTPException(status_code=400, detail="This departure has already left — contact the carrier")
    
    schedule = await db.get(DeliverySchedule, booking.schedule_id)
    refunded = await _refund_booking(db, booking, f"you cancelled {schedule.route_name if schedule else 'a booking'}")
    await db.commit()
    if schedule:
        await _notify(db, schedule.provider_id, "Booking cancelled",
                      f"{booking.slots_booked} slot(s) on {schedule.route_name} ({booking.departure_date}) were released",
                      "/schedules/manage")
    
    return {"message": "Booking cancelled", "booking_id": booking_id, "refunded": refunded}


async def _carrier_booking(db: AsyncSession, booking_id: str, user: User):
    booking = await db.get(ScheduleBooking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    schedule = await db.get(DeliverySchedule, booking.schedule_id)
    if not schedule or schedule.provider_id != user.id:
        raise HTTPException(status_code=403, detail="Not your schedule")
    if booking.status != "confirmed":
        raise HTTPException(status_code=400, detail=f"Booking is already {booking.status}")
    return booking, schedule


@router.get("/api/schedules/{schedule_id}/bookings")
async def schedule_bookings_for_carrier(
    schedule_id: str,
    date: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Carrier's manifest: who booked which departure."""
    schedule = await db.get(DeliverySchedule, schedule_id)
    if not schedule or schedule.provider_id != user.id:
        raise HTTPException(status_code=404, detail="Schedule not found")
    q = select(ScheduleBooking, User).join(User, User.id == ScheduleBooking.user_id).where(
        ScheduleBooking.schedule_id == schedule_id)
    if date:
        q = q.where(ScheduleBooking.departure_date == date_type.fromisoformat(date))
    rows = (await db.execute(q.order_by(ScheduleBooking.departure_date, ScheduleBooking.created_at))).all()
    return {"bookings": [{
        "id": b.id,
        "departure_date": b.departure_date.isoformat(),
        "slots_booked": b.slots_booked,
        "total_price": b.total_price,
        "status": b.status,
        "customer_name": u.business_name or u.full_name,
        "customer_phone": u.phone,
        "package_description": b.package_description,
        "pickup_address": b.pickup_address,
        "recipient_name": b.recipient_name,
        "recipient_phone": b.recipient_phone,
    } for b, u in rows]}


@router.put("/api/schedule-bookings/{booking_id}/complete")
async def complete_schedule_booking(
    booking_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Carrier marks a booking delivered → held payment released, minus strapQ's commission."""
    booking, schedule = await _carrier_booking(db, booking_id, user)
    if booking.departure_date > _today():
        raise HTTPException(status_code=400, detail="You can mark it delivered on or after the departure date")
    
    gross = money(booking.total_price or 0)
    commission = pct(gross, COMMISSION_RATE)
    net = sub(gross, commission)
    booking.status = "completed"
    if net > 0:
        carrier = await lock_user(db, user.id)
        before = carrier.wallet_balance or 0
        carrier.wallet_balance = add(before, net)
        db.add(WalletTransaction(
            user_id=carrier.id, transaction_type="schedule_payout", amount=net,
            balance_before=before, balance_after=carrier.wallet_balance,
            description=f"{schedule.route_name} · {booking.departure_date} "
                        f"(₦{gross:,.0f} less {COMMISSION_RATE:.0%} commission ₦{commission:,.0f})",
            reference=_ref(booking.id),
        ))
    await db.commit()
    await _notify(db, booking.user_id, "Delivered",
                  f"Your {schedule.route_name} shipment ({booking.departure_date}) was marked delivered")
    return {"message": "Marked delivered", "payout": net, "commission": commission}


@router.put("/api/schedule-bookings/{booking_id}/reject")
async def reject_schedule_booking(
    booking_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Carrier can't carry it → buyer refunded in full."""
    booking, schedule = await _carrier_booking(db, booking_id, user)
    refunded = await _refund_booking(db, booking, f"{schedule.route_name} couldn't take your booking")
    await db.commit()
    await _notify(db, booking.user_id, "Booking declined — refunded",
                  f"{schedule.route_name} ({booking.departure_date}) couldn't take your booking. ₦{refunded:,.0f} refunded.")
    return {"message": "Booking declined and refunded", "refunded": refunded}


