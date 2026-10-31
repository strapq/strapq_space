# /app/backend/routers/drivers.py
# Driver endpoints — availability, location, jobs/offers, trips, ratings.
#
# Availability model:
#   POST /api/driver/availability {mode: "available"|"new_trip"|"offline", lat, lng}
#     available : start of shift. GPS fix + reverse-geocoded city -> searchable.
#     new_trip  : finished a delivery. Same as available, from the drop-off spot.
#     offline   : stop receiving offers; open offers are withdrawn and refilled.
#   POST /api/driver/location?lat=&lng=  — 60s heartbeat while available/busy.
#
# Offers: see services/matching.fill_offers — each order holds up to 3 live
# offers (OrderOffer rows). First driver to accept wins; rejections refill.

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
    DeliverySchedule, ScheduleBooking,
    DriverTrip, OrderOffer,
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
from services.matching import (
    fill_offers, expire_driver_offers, get_driver_trip_stats, DELIVERY_ASSET_TYPES,
)
from services.geo_city import reverse_geocode_city
from services.delivery_codes import issue_codes_for_order, send_code_emails
from services import order_state
from routers.handover import handover_summary
from config import REQUIRE_DELIVERY_CODE


router = APIRouter(tags=['Drivers'])

CLOSED_ORDER_STATUSES = ("delivered", "cancelled", "completed")
# If the city lookup fails, keep the previous city only if the driver hasn't moved far
CITY_REUSE_RADIUS_KM = 15


def _iso(dt):
    return dt.isoformat() if dt else None


def _location_dict(prefix: str, o: Order) -> dict:
    return {
        "city": getattr(o, f"{prefix}_city"),
        "state": getattr(o, f"{prefix}_state"),
        "address": getattr(o, f"{prefix}_address"),
        "lat": getattr(o, f"{prefix}_lat"),
        "lng": getattr(o, f"{prefix}_lng"),
    }


async def _active_trip_order(user: User, db: AsyncSession) -> Optional[Order]:
    """The accepted, not-yet-finished order this driver is working on (if any)."""
    result = await db.execute(
        select(Order).where(and_(
            Order.assigned_driver_id == user.id,
            Order.job_accepted_at.isnot(None),
            Order.status.notin_(CLOSED_ORDER_STATUSES),
        )).order_by(Order.job_accepted_at.desc()).limit(1)
    )
    return result.scalar_one_or_none()


async def _matchability_issues(user: User, db: AsyncSession) -> list[str]:
    """Plain-language reasons this driver would be skipped by the matcher."""
    issues = []
    if user.verification_status != "verified":
        issues.append("Your account isn't verified yet. You'll start receiving jobs once verification is approved.")
    if not user.driver_onboarding_complete:
        issues.append("Finish driver onboarding (vehicle details) to receive jobs.")
    is_driver_role = user.active_role == "driver" or (
        user.active_role == "provider" and getattr(user, "offers_transportation", False)
    )
    if not is_driver_role:
        issues.append("Switch to your driver role to receive delivery jobs.")
    asset = (await db.execute(
        select(Asset.id).where(and_(
            Asset.owner_id == user.id,
            Asset.status == "available",
            Asset.asset_type.in_(list(DELIVERY_ASSET_TYPES)),
        )).limit(1)
    )).scalar_one_or_none()
    if not asset:
        issues.append("No available vehicle is linked to your account.")
    if not user.current_city_key and (user.driver_status or "offline") != "offline":
        issues.append("We couldn't detect your city. Tap 'Go Available' again to retry.")
    return issues


def _availability_payload(user: User, active_order: Optional[Order], issues: list[str]) -> dict:
    status = user.driver_status or "offline"
    return {
        "status": status,
        "available": status == "online",
        "city": user.current_city,
        "lat": user.current_lat,
        "lng": user.current_lng,
        "last_location_at": _iso(user.last_location_at),
        "active_trip": {
            "order_id": active_order.id,
            "tracking_code": active_order.tracking_code,
            "status": active_order.status,
        } if active_order else None,
        # Finished a delivery but still marked busy -> show "Ready for New Trip"
        "can_start_new_trip": status in ("busy", "online") and active_order is None,
        "matchable": status == "online" and not issues,
        "issues": issues,
    }


async def _apply_city(user: User, lat: float, lng: float, prev_lat, prev_lng) -> None:
    geo = await reverse_geocode_city(lat, lng)
    if geo and geo.get("key"):
        user.current_city = geo["city"]
        user.current_city_key = geo["key"]
        return
    moved_far = (
        prev_lat is None or prev_lng is None
        or calculate_distance(lat, lng, prev_lat, prev_lng) > CITY_REUSE_RADIUS_KM
    )
    if moved_far:
        # Don't keep matching the driver against a city they've left
        user.current_city = None
        user.current_city_key = None


# ==================== DRIVER ENDPOINTS ====================

@router.get("/api/driver/jobs")
async def get_driver_jobs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Jobs this driver has accepted (active + history)."""
    orders_result = await db.execute(
        select(Order).where(and_(
            Order.assigned_driver_id == user.id,
            Order.job_accepted_at.isnot(None),
        )).order_by(Order.created_at.desc())
    )
    orders = orders_result.scalars().all()

    jobs = [{
        "id": o.id,
        "tracking_code": o.tracking_code,
        "order_type": o.order_type,
        "status": o.status,
        "pickup_location": _location_dict("pickup", o),
        "delivery_location": _location_dict("delivery", o),
        "items": o.items or [],
        "total_price": o.total_price,
        "delivery_fee": o.delivery_fee,
        "notes": o.notes,
        "accepted_at": _iso(o.job_accepted_at),
        "driver_rating": o.driver_rating,
        "created_at": _iso(o.created_at),
        "handover": handover_summary(o),
    } for o in orders]

    stats = {
        "total": len(jobs),
        "in_transit": len([j for j in jobs if j["status"] == "in_transit"]),
        "completed": len([j for j in jobs if j["status"] == "delivered"]),
    }

    return {"jobs": jobs, "stats": stats}


@router.get("/api/driver/stats")
async def get_driver_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Get assets count
    assets_result = await db.execute(
        select(func.count()).select_from(Asset).where(Asset.owner_id == user.id)
    )
    total_assets = assets_result.scalar()

    active_result = await db.execute(
        select(func.count()).select_from(Asset).where(
            and_(Asset.owner_id == user.id, Asset.status == "available")
        )
    )
    active_assets = active_result.scalar()

    # Get trip stats from the trip log
    trip_stats = await get_driver_trip_stats(user.id, db)

    return {
        "total_assets": total_assets,
        "active_assets": active_assets,
        "driver_status": user.driver_status or "offline",
        "current_city": user.current_city,
        "completed_jobs": trip_stats["completed"],
        "cancelled_jobs": trip_stats["cancelled"],
        "completion_rate": trip_stats["completion_rate"],
        "total_distance_km": trip_stats["total_distance_km"],
        "total_earnings": trip_stats["total_earnings"],
        "rating": user.rating,
        "total_ratings": user.total_ratings,
        "trust_tier": user.trust_tier,
    }


# ==================== DRIVER AVAILABILITY & LOCATION ====================


@router.get("/api/driver/availability")
async def get_driver_availability(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Current availability, city and whether the matcher can see this driver."""
    active = await _active_trip_order(user, db)
    issues = await _matchability_issues(user, db)
    return _availability_payload(user, active, issues)


@router.post("/api/driver/availability")
async def set_driver_availability(
    body: DriverAvailabilityRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Go available / start a new trip / go offline.
    available and new_trip both require a GPS fix; the server resolves the city
    from it so the driver is matched to orders picked up in that city.
    """
    if body.mode == "offline":
        user.driver_status = "offline"
        await db.commit()
        withdrawn = await expire_driver_offers(user.id, db)
        active = await _active_trip_order(user, db)
        payload = _availability_payload(user, active, [])
        payload.update({
            "mode": "offline",
            "withdrawn_offers": withdrawn,
            "message": "You're offline. You won't receive new jobs.",
        })
        return payload

    if body.lat is None or body.lng is None:
        raise HTTPException(
            status_code=400,
            detail="Your location is required to go available. Allow location access and try again.",
        )

    active = await _active_trip_order(user, db)
    if active:
        raise HTTPException(
            status_code=409,
            detail=f"Finish delivery {active.tracking_code} before taking a new trip.",
        )

    prev_lat, prev_lng = user.current_lat, user.current_lng
    user.current_lat = body.lat
    user.current_lng = body.lng
    user.last_location_at = datetime.now(timezone.utc)
    await _apply_city(user, body.lat, body.lng, prev_lat, prev_lng)
    user.driver_status = "online"
    await db.commit()

    issues = await _matchability_issues(user, db)
    where = user.current_city or "your area"
    payload = _availability_payload(user, None, issues)
    payload.update({
        "mode": body.mode,
        "message": (
            f"Ready for a new trip from {where}" if body.mode == "new_trip"
            else f"You're available in {where}"
        ),
    })
    return payload


@router.post("/api/driver/status")
async def update_driver_status(
    status: str = Query(..., pattern="^(online|busy|away|offline)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Low-level status toggle (prefer POST /api/driver/availability, which also
    captures location and city).
    - online:  visible in matching, can receive job offers
    - busy:    currently on a trip, won't receive new offers
    - away:    not available for instant deliveries, but can be matched for scheduled ones
    - offline: not working, invisible to matching
    """
    user.driver_status = status
    await db.commit()

    if status in ("offline", "busy"):
        await expire_driver_offers(user.id, db, reason=f"driver_{status}")

    return {
        "status": status,
        "message": f"You are now {status}",
    }


@router.post("/api/driver/location")
async def update_driver_location(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    GPS heartbeat (every ~60s while available or on a trip). Keeps the driver's
    location fresh for matching (stale after 30 min). Does NOT change status:
    going online is an explicit action via /api/driver/availability.
    """
    user.current_lat = lat
    user.current_lng = lng
    user.last_location_at = datetime.now(timezone.utc)

    # Lazily resolve the city if an earlier lookup failed
    if not user.current_city_key and user.driver_status in ("online", "away"):
        geo = await reverse_geocode_city(lat, lng)
        if geo and geo.get("key"):
            user.current_city = geo["city"]
            user.current_city_key = geo["key"]

    await db.commit()

    return {
        "status": user.driver_status,
        "city": user.current_city,
        "lat": lat,
        "lng": lng,
        "timestamp": user.last_location_at.isoformat(),
    }


# ==================== TRIP HISTORY ====================


@router.get("/api/driver/trips")
async def get_driver_trips(
    status: Optional[str] = Query(None, pattern="^(started|completed|cancelled)$"),
    limit: int = Query(default=50, le=200),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get driver's trip history with optional status filter."""
    query = select(DriverTrip).where(DriverTrip.driver_id == user.id)

    if status:
        query = query.where(DriverTrip.status == status)

    query = query.order_by(DriverTrip.started_at.desc()).limit(limit)

    result = await db.execute(query)
    trips = result.scalars().all()

    return {"trips": [{
        "id": t.id,
        "order_id": t.order_id,
        "status": t.status,
        "started_at": _iso(t.started_at),
        "completed_at": _iso(t.completed_at),
        "cancelled_at": _iso(t.cancelled_at),
        "distance_km": t.distance_km,
        "duration_minutes": t.duration_minutes,
        "earnings": t.earnings,
        "commission_deducted": t.commission_deducted,
        "pickup_lat": t.pickup_lat,
        "pickup_lng": t.pickup_lng,
        "dropoff_lat": t.dropoff_lat,
        "dropoff_lng": t.dropoff_lng,
    } for t in trips]}


# ==================== JOB OFFERS / ACCEPTANCE FLOW ====================


@router.get("/api/driver/pending-jobs")
async def get_pending_jobs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Live job offers awaiting this driver's accept/reject."""
    rows = await db.execute(
        select(OrderOffer, Order)
        .join(Order, Order.id == OrderOffer.order_id)
        .where(and_(
            OrderOffer.driver_id == user.id,
            OrderOffer.status == "offered",
            Order.job_accepted_at.is_(None),
            Order.status.notin_(CLOSED_ORDER_STATUSES),
        ))
        .order_by(OrderOffer.offered_at.desc())
    )

    return {"pending_jobs": [{
        "id": o.id,
        "offer_id": offer.id,
        "tracking_code": o.tracking_code,
        "order_type": o.order_type,
        "pickup_location": _location_dict("pickup", o),
        "delivery_location": _location_dict("delivery", o),
        "items": o.items or [],
        "total_price": o.total_price,
        "delivery_fee": o.delivery_fee,
        "notes": o.notes,
        "distance_km": offer.distance_km,
        "eta_minutes": offer.eta_minutes,
        "offered_at": _iso(offer.offered_at) or _iso(o.created_at),
    } for offer, o in rows.all()]}


@router.post("/api/driver/jobs/{order_id}/accept")
async def accept_job(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Driver accepts an offer. First accept wins (atomic conditional update)."""

    offer = (await db.execute(
        select(OrderOffer)
        .where(and_(OrderOffer.order_id == order_id, OrderOffer.driver_id == user.id))
        .with_for_update()
    )).scalar_one_or_none()
    if not offer:
        raise HTTPException(status_code=403, detail="This job was not offered to you")
    if offer.status != "offered":
        raise HTTPException(status_code=409, detail="This offer is no longer available")

    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    now = datetime.now(timezone.utc)

    if order.job_accepted_at or order.status in CLOSED_ORDER_STATUSES:
        offer.status = "superseded"
        offer.responded_at = now
        await db.commit()
        raise HTTPException(status_code=409, detail="Job already accepted by another driver")

    current = await _active_trip_order(user, db)
    if current:
        raise HTTPException(
            status_code=409,
            detail=f"Finish delivery {current.tracking_code} before accepting another job.",
        )

    # WALLET CHECK: Ensure driver/provider can cover StrapQ commission
    delivery_fee = order.delivery_fee or order.total_price or 0
    if delivery_fee > 0:
        wallet_check = await check_wallet_for_job(user, delivery_fee, db)
        if not wallet_check.get("allowed"):
            raise HTTPException(
                status_code=402,
                detail={
                    "message": wallet_check.get("message", "Insufficient wallet balance"),
                    "commission": wallet_check.get("commission", 0),
                    "dva_details": wallet_check.get("dva_details")
                }
            )

    # Atomic claim: only succeeds if nobody else accepted in the meantime
    claim = await db.execute(
        update(Order)
        .where(and_(Order.id == order_id, Order.job_accepted_at.is_(None)))
        .values(
            job_accepted_at=now,
            assigned_driver_id=user.id,
            assigned_assets=[offer.asset_id] if offer.asset_id else [],
            status="matched" if REQUIRE_DELIVERY_CODE else "in_transit",
        )
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount == 0:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Job already accepted by another driver")

    offer.status = "accepted"
    offer.responded_at = now

    # Withdraw the other live offers for this order
    await db.execute(
        update(OrderOffer)
        .where(and_(
            OrderOffer.order_id == order_id,
            OrderOffer.id != offer.id,
            OrderOffer.status == "offered",
        ))
        .values(status="superseded", responded_at=now)
        .execution_options(synchronize_session=False)
    )

    user.driver_status = "busy"

    db.add(DriverTrip(
        driver_id=user.id,
        order_id=order_id,
        status="started",
        started_at=now,
        pickup_lat=order.pickup_lat,
        pickup_lng=order.pickup_lng,
        dropoff_lat=order.delivery_lat,
        dropoff_lng=order.delivery_lng,
    ))

    # Recipient's one-time delivery code (same transaction as the claim)
    await db.refresh(order)
    issued = await issue_codes_for_order(db, order)

    await db.commit()
    await send_code_emails(order, issued)

    # This driver's other open offers are moot while busy — free those slots
    await expire_driver_offers(user.id, db, reason="driver_busy")

    await notify_user(order.merchant_id, "Job Accepted!",
        f"Your delivery {order.tracking_code} has been accepted by {user.full_name or 'a driver'}.",
        f"/track/{order.tracking_code}", db)

    return {"message": "Job accepted", "tracking_code": order.tracking_code}


@router.post("/api/driver/jobs/{order_id}/release")
async def release_job(
    order_id: str,
    action: JobActionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Driver hands back an accepted job BEFORE pickup (replaces driver 'cancel').
    The order returns to the pool and is re-offered to other drivers; this
    driver is not offered it again. The recipient's delivery code stays valid.
    """
    order = (await db.execute(
        select(Order).where(Order.id == order_id).with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.assigned_driver_id != user.id or not order.job_accepted_at:
        raise HTTPException(status_code=403, detail="This job is not assigned to you")
    if order.pickup_verified:
        raise HTTPException(status_code=409, detail="Goods have been picked up — the job can no longer be released")
    if order.status == order_state.MATCHED:
        order_state.assert_transition(order.status, order_state.PENDING)
    elif order.status != order_state.IN_TRANSIT:
        # in_transit-before-pickup only exists while REQUIRE_DELIVERY_CODE is off
        raise HTTPException(status_code=409, detail=f"Job cannot be released while order is '{order.status}'")

    now = datetime.now(timezone.utc)
    reason = (action.reason or "")[:255] or None
    order.status = order_state.PENDING
    order.assigned_driver_id = None
    order.job_accepted_at = None
    order.assigned_assets = []
    order.pickup_driver_item_count = None

    await db.execute(
        update(OrderOffer)
        .where(and_(OrderOffer.order_id == order_id, OrderOffer.driver_id == user.id,
                    OrderOffer.status == "accepted"))
        .values(status="released", reason=reason, responded_at=now)
        .execution_options(synchronize_session=False)
    )
    await db.execute(
        update(DriverTrip)
        .where(and_(DriverTrip.order_id == order_id, DriverTrip.driver_id == user.id,
                    DriverTrip.status == "started"))
        .values(status="cancelled", cancelled_at=now, cancel_reason=reason or "released_by_driver")
        .execution_options(synchronize_session=False)
    )
    user.driver_status = "online"
    await db.commit()

    result = await fill_offers(order, db)
    await notify_user(order.merchant_id, "Driver released the job",
        f"The driver handed back {order.tracking_code} before pickup. "
        + ("We're offering it to other drivers now." if result["active_count"] else
           "We'll offer it to drivers as they come online."),
        f"/track/{order.tracking_code}", db)
    return {"message": "Job released", "replacements_offered": len(result["new"])}


@router.post("/api/driver/jobs/{order_id}/reject")
async def reject_job(
    order_id: str,
    action: JobActionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Driver rejects an offer. The slot is refilled with the next-best driver in the city."""

    offer = (await db.execute(
        select(OrderOffer).where(and_(
            OrderOffer.order_id == order_id,
            OrderOffer.driver_id == user.id,
            OrderOffer.status == "offered",
        ))
    )).scalar_one_or_none()
    if not offer:
        raise HTTPException(status_code=409, detail="This offer is no longer available")

    now = datetime.now(timezone.utc)
    offer.status = "rejected"
    offer.reason = (action.reason or "")[:255] or None
    offer.responded_at = now
    await db.commit()

    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        return {"message": "Job rejected", "replacements_offered": 0}

    result = await fill_offers(order, db)

    if result["active_count"] == 0 and not order.job_accepted_at:
        order.job_rejected_at = now
        order.rejection_reason = offer.reason
        await db.commit()
        await notify_user(order.merchant_id, "Still looking for a driver",
            f"No available drivers in {result['city'] or 'your area'} have taken {order.tracking_code} yet. "
            "We'll keep offering it as drivers come online.",
            "/orders", db)

    return {
        "message": "Job rejected",
        "replacements_offered": len(result["new"]),
    }


# ==================== DRIVER RATING SYSTEM ====================


@router.post("/api/orders/{order_id}/rate")
async def rate_driver(
    order_id: str,
    rating_data: RatingRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Customer rates driver after delivery completion"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify the user is the merchant who placed this order
    if order.merchant_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to rate this order")
    
    # Check if order is delivered
    if order.status != "delivered":
        raise HTTPException(status_code=400, detail="Can only rate completed deliveries")
    
    # Check if already rated
    if order.driver_rating:
        raise HTTPException(status_code=400, detail="Order already rated")
    
    # Save rating on order
    await db.execute(
        update(Order).where(Order.id == order_id).values(
            driver_rating=rating_data.rating,
            driver_review=rating_data.review,
            rated_at=datetime.now(timezone.utc)
        )
    )
    
    # Update driver's overall rating
    driver_id = order.assigned_driver_id
    if driver_id:
        # Get all ratings for this driver
        ratings_result = await db.execute(
            select(Order.driver_rating).where(and_(
                Order.assigned_driver_id == driver_id,
                Order.driver_rating != None
            ))
        )
        all_ratings = [r[0] for r in ratings_result.fetchall()]
        all_ratings.append(rating_data.rating)
        
        avg_rating = sum(all_ratings) / len(all_ratings)
        
        await db.execute(
            update(User).where(User.id == driver_id).values(
                rating=round(avg_rating, 2),
                total_ratings=len(all_ratings)
            )
        )
    
    # Also update logistics partner rating if applicable
    if order.assigned_partner_id:
        partner_ratings_result = await db.execute(
            select(Order.driver_rating).where(and_(
                Order.assigned_partner_id == order.assigned_partner_id,
                Order.driver_rating != None
            ))
        )
        partner_ratings = [r[0] for r in partner_ratings_result.fetchall()]
        partner_ratings.append(rating_data.rating)
        
        partner_avg = sum(partner_ratings) / len(partner_ratings)
        
        await db.execute(
            update(LogisticsPartner).where(LogisticsPartner.id == order.assigned_partner_id).values(
                rating=round(partner_avg, 2),
                completed_jobs=LogisticsPartner.completed_jobs + 1
            )
        )
    
    await db.commit()
    
    # Notify driver of rating
    if driver_id:
        await notify_user(driver_id, "New Rating Received!",
            f"You received a {rating_data.rating}-star rating for order {order.tracking_code}",
            "/driver", db)
        # Re-evaluate trust tier after rating (rating affects tier criteria)
        await evaluate_trust_tier(driver_id, db)
    
    return {"message": "Rating submitted", "rating": rating_data.rating}


@router.get("/api/orders/{order_id}/rating")
async def get_order_rating(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get rating for an order"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    return {
        "order_id": order_id,
        "rating": order.driver_rating,
        "review": order.driver_review,
        "rated_at": order.rated_at.isoformat() if order.rated_at else None,
        "can_rate": order.status == "delivered" and order.driver_rating is None and order.merchant_id == user.id
    }
