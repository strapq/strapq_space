# /app/backend/routers/schedules.py
# Auto-extracted from server.py — Schedules endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
import logging
from services.money import money, D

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


@router.post("/api/schedules")
async def create_schedule(
    body: ScheduleCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Provider creates a delivery schedule."""
    if user.active_role != "provider":
        raise HTTPException(status_code=403, detail="Only providers can create schedules")
    
    if body.schedule_type not in ("recurring", "one_time"):
        raise HTTPException(status_code=400, detail="schedule_type must be 'recurring' or 'one_time'")
    
    from datetime import date as date_type
    one_time_date = None
    if body.schedule_type == "one_time" and body.one_time_date:
        one_time_date = date_type.fromisoformat(body.one_time_date)
    
    schedule = DeliverySchedule(
        provider_id=user.id,
        route_name=body.route_name.strip(),
        origin_city=body.origin_city.strip(),
        origin_state=body.origin_state.strip(),
        origin_address=body.origin_address,
        destination_city=body.destination_city.strip(),
        destination_state=body.destination_state.strip(),
        destination_address=body.destination_address,
        schedule_type=body.schedule_type,
        departure_time=body.departure_time.strip(),
        estimated_arrival=body.estimated_arrival,
        days_of_week=body.days_of_week or [],
        one_time_date=one_time_date,
        total_slots=body.total_slots,
        price_per_slot=body.price_per_slot,
        vehicle_type=body.vehicle_type,
        is_active=True,
    )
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
    page: int = 1,
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
):
    """Browse active delivery schedules (public, no auth required)."""
    query = select(DeliverySchedule).where(DeliverySchedule.is_active == True)
    
    if origin:
        query = query.where(func.lower(DeliverySchedule.origin_city) == origin.lower().strip())
    if destination:
        query = query.where(func.lower(DeliverySchedule.destination_city) == destination.lower().strip())
    
    query = query.order_by(DeliverySchedule.created_at.desc()).offset((page - 1) * limit).limit(limit)
    
    result = await db.execute(query)
    schedules = result.scalars().all()
    
    # Fetch provider info for each schedule
    provider_ids = list(set(s.provider_id for s in schedules))
    providers = {}
    if provider_ids:
        prov_result = await db.execute(select(User).where(User.id.in_(provider_ids)))
        for p in prov_result.scalars().all():
            providers[p.id] = p
    
    # If date filter, compute available slots for that date
    from datetime import date as date_type
    filter_date = date_type.fromisoformat(date) if date else None
    
    items = []
    for s in schedules:
        data = _serialize_schedule(s, providers.get(s.provider_id))
        
        # Calculate available slots for the requested date (or next departure)
        if filter_date:
            booked_result = await db.execute(
                select(func.coalesce(func.sum(ScheduleBooking.slots_booked), 0))
                .where(and_(
                    ScheduleBooking.schedule_id == s.id,
                    ScheduleBooking.departure_date == filter_date,
                    ScheduleBooking.status != "cancelled"
                ))
            )
            booked = booked_result.scalar() or 0
            data["available_slots"] = max(0, s.total_slots - booked)
            data["query_date"] = filter_date.isoformat()
        
        items.append(data)
    
    return {"schedules": items, "page": page, "limit": limit}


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
    
    from datetime import date as date_type
    one_time_date = None
    if body.schedule_type == "one_time" and body.one_time_date:
        one_time_date = date_type.fromisoformat(body.one_time_date)
    
    await db.execute(
        update(DeliverySchedule).where(DeliverySchedule.id == schedule_id).values(
            route_name=body.route_name.strip(),
            origin_city=body.origin_city.strip(),
            origin_state=body.origin_state.strip(),
            origin_address=body.origin_address,
            destination_city=body.destination_city.strip(),
            destination_state=body.destination_state.strip(),
            destination_address=body.destination_address,
            schedule_type=body.schedule_type,
            departure_time=body.departure_time.strip(),
            estimated_arrival=body.estimated_arrival,
            days_of_week=body.days_of_week or [],
            one_time_date=one_time_date,
            total_slots=body.total_slots,
            price_per_slot=body.price_per_slot,
            vehicle_type=body.vehicle_type,
        )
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
    await db.commit()
    
    return {"message": "Schedule deactivated"}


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
    
    from datetime import date as date_type
    departure_date = date_type.fromisoformat(body.departure_date)
    
    # Check available slots
    booked_result = await db.execute(
        select(func.coalesce(func.sum(ScheduleBooking.slots_booked), 0))
        .where(and_(
            ScheduleBooking.schedule_id == schedule_id,
            ScheduleBooking.departure_date == departure_date,
            ScheduleBooking.status != "cancelled"
        ))
    )
    booked = booked_result.scalar() or 0
    available = schedule.total_slots - booked
    
    if body.slots_booked > available:
        raise HTTPException(
            status_code=400,
            detail=f"Only {available} slots available on {departure_date}. Requested: {body.slots_booked}"
        )
    
    total_price = money(body.slots_booked * D(schedule.price_per_slot))
    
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
    await db.commit()
    await db.refresh(booking)
    
    return {
        "message": "Booking confirmed",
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
    """Cancel a schedule booking."""
    booking = await db.get(ScheduleBooking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.user_id != user.id:
        raise HTTPException(status_code=403, detail="You can only cancel your own bookings")
    if booking.status != "confirmed":
        raise HTTPException(status_code=400, detail="Only confirmed bookings can be cancelled")
    
    booking.status = "cancelled"
    await db.commit()
    
    return {"message": "Booking cancelled", "booking_id": booking_id}


