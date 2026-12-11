# /app/backend/routers/drivers.py
# Driver endpoints — availability, location, jobs/offers, trips, ratings.
#
# Availability model:
#   POST /api/driver/availability {mode: "available"|"new_trip"|"offline", lat, lng}
#     available : start of shift. GPS fix + reverse-geocoded city -> searchable.
#     new_trip  : finished a delivery. Same as available, from the drop-off spot.
#     offline   : stop receiving offers; open offers are withdrawn and refilled.
#   POST /api/driver/location {lat, lng, speed?, heading?} — 30-60s GPS fix while
#     available/busy; also trails every active order (services/driver_location.py).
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
from services.driver_location import record_driver_location, payout_for
from dependencies import require_admin
from pydantic import BaseModel, Field
from services.delivery_codes import issue_codes_for_order, send_code_emails
from services import order_state
from routers.handover import handover_summary
from config import REQUIRE_DELIVERY_CODE, MAX_DRIVER_ACTIVE_ORDERS
from services.job_claim import (
    claim_order, active_order_count, driver_capacity, close_negotiations, company_partner_for_driver,
)
from services import negotiation as negotiation_rules
from services.job_view import pre_accept_locations, safe_items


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
    if (user.driver_status or "offline") != "offline":
        from services.matching import LOCATION_STALE_MINUTES
        seen = user.last_location_at
        if seen is not None and seen.tzinfo is None:
            seen = seen.replace(tzinfo=timezone.utc)
        if seen is None or seen < datetime.now(timezone.utc) - timedelta(minutes=LOCATION_STALE_MINUTES):
            issues.append("Your location is out of date. Tap 'Refresh location' so nearby jobs can find you.")
    return issues


def _availability_payload(user: User, active_order: Optional[Order], issues: list[str],
                          active_count: int = 0, capacity: int = 1) -> dict:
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
        # Multi-order: how many accepted orders are in progress vs the driver's limit
        "active_count": active_count,
        "capacity": capacity,
        "max_active_orders": int(user.max_active_orders or 1),
        # Finished a delivery but still marked busy -> show "Ready for New Trip"
        "can_start_new_trip": status in ("busy", "online") and active_count < capacity,
        "matchable": status == "online" and not issues,
        "issues": issues,
    }


async def _capacity_state(user: User, db: AsyncSession) -> tuple[int, int]:
    """(active orders, capacity) for a driver."""
    return await active_order_count(db, user.id), await driver_capacity(db, user)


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
        **payout_for(o.delivery_fee),
        "payment_method": o.payment_method,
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
    active_count, capacity = await _capacity_state(user, db)
    return _availability_payload(user, active, issues, active_count, capacity)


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
        active_count, capacity = await _capacity_state(user, db)
        payload = _availability_payload(user, active, [], active_count, capacity)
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
    active_count, capacity = await _capacity_state(user, db)
    if active and active_count >= capacity:
        raise HTTPException(
            status_code=409,
            detail=(f"Finish delivery {active.tracking_code} before taking a new trip." if capacity == 1 else
                    f"You're at your limit of {capacity} active deliveries. Finish one to take more."),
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
    payload = _availability_payload(user, active, issues, active_count, capacity)
    payload.update({
        "mode": body.mode,
        "message": (
            f"Ready for a new trip from {where}" if body.mode == "new_trip"
            else f"You're available in {where}"
        ),
    })
    return payload


@router.get("/api/driver/preferences")
async def get_driver_preferences(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Driver's multi-order setting and the most they're allowed to pick."""
    partner = await company_partner_for_driver(db, user)
    allowed_max = MAX_DRIVER_ACTIVE_ORDERS
    if partner and partner.max_orders_per_driver:
        allowed_max = max(1, min(allowed_max, int(partner.max_orders_per_driver)))
    active_count, capacity = await _capacity_state(user, db)
    return {
        "max_active_orders": int(user.max_active_orders or 1),
        "allowed_max": allowed_max,
        "capacity": capacity,
        "active_count": active_count,
        "company": partner.business_name if partner else None,
    }


@router.put("/api/driver/preferences")
async def update_driver_preferences(
    body: DriverPreferencesRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Set how many orders the driver is willing to carry at once (capped by their company)."""
    user.max_active_orders = body.max_active_orders
    active_count, capacity = await _capacity_state(user, db)
    # Raising the limit while busy puts the driver back in the pool
    if user.driver_status == "busy" and active_count < capacity:
        user.driver_status = "online"
    await db.commit()
    if active_count >= capacity and user.driver_status == "online":
        user.driver_status = "busy"
        await db.commit()
        await expire_driver_offers(user.id, db, reason="driver_busy")
    return await get_driver_preferences(user, db)


@router.post("/api/driver/status")
async def update_driver_status(
    status: str = Query(..., pattern="^(online|busy|away|offline)$"),
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    """
    ADMIN/support only: low-level status toggle on the caller's own account.
    Drivers use POST /api/driver/availability, which also captures location and
    city (going online without a GPS fix would make the driver unmatchable).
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


class DriverLocationBody(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    speed: Optional[float] = None
    heading: Optional[float] = None


@router.post("/api/driver/location")
async def update_driver_location(
    body: Optional[DriverLocationBody] = None,
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    speed: Optional[float] = Query(None),
    heading: Optional[float] = Query(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    THE driver GPS endpoint (web + mobile, foreground + background), every ~30-60s
    while available or on a trip. JSON body {lat, lng, speed?, heading?} (or legacy
    query params).

    - Keeps the driver's location fresh for matching (stale after 30 min).
    - Appends a tracking point to every active order the driver is carrying and
      returns distance / ETA for each.
    Does NOT change status: going online is explicit via /api/driver/availability.
    """
    if body is not None:
        lat, lng, speed, heading = body.lat, body.lng, body.speed, body.heading
    if lat is None or lng is None:
        raise HTTPException(status_code=422, detail="lat and lng are required")

    # Lazily resolve the city if an earlier lookup failed
    if not user.current_city_key and user.driver_status in ("online", "away"):
        geo = await reverse_geocode_city(lat, lng)
        if geo and geo.get("key"):
            user.current_city = geo["city"]
            user.current_city_key = geo["key"]

    result = await record_driver_location(db, user, lat, lng, speed, heading)

    return {
        "status": user.driver_status,
        "city": user.current_city,
        "lat": lat,
        "lng": lng,
        "timestamp": result["timestamp"],
        "active_orders": result["active_orders"],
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
    """Live job offers awaiting this driver's accept/reject (with negotiation state)."""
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

    jobs = []
    for offer, o in rows.all():
        policy = await negotiation_rules.driver_policy(db, o, user)
        neg = await negotiation_rules.active_negotiation(db, o.id, user.id)
        partner = await db.get(LogisticsPartner, o.assigned_partner_id) if o.assigned_partner_id else None
        pickup_view, drop_view = pre_accept_locations(o)
        jobs.append({
            "id": o.id,
            "offer_id": offer.id,
            "tracking_code": o.tracking_code,
            "order_type": o.order_type,
            # Instant: full addresses. Later: city/state + landmark until accepted (services/job_view.py)
            "pickup_location": pickup_view,
            "delivery_location": drop_view,
            "is_instant": o.is_instant is not False,
            "preferred_date": o.preferred_date,
            "date_window_end": o.date_window_end,
            "from_saved_customer": o.delivery_audience in ("my_drivers", "both")
                                   and user.id in (o.target_driver_ids or []),
            "items": safe_items(o.items),
            "total_price": o.total_price,
            "delivery_fee": o.delivery_fee,
            **payout_for(o.delivery_fee),
            "payment_method": o.payment_method,
            "vehicle_type": o.vehicle_type,
            "vehicle_types": o.vehicle_types or ([o.vehicle_type] if o.vehicle_type else []),
            "notes": o.notes,
            "distance_km": offer.distance_km,
            "eta_minutes": offer.eta_minutes,
            "offered_at": _iso(offer.offered_at) or _iso(o.created_at),
            "carrier": partner.business_name if partner else None,
            "can_negotiate": policy["allowed"],
            "max_price": policy["max_price"],
            "negotiation_note": policy["reason"],
            "negotiation": negotiation_rules.serialize(neg, "driver") if negotiation_rules.is_live(neg) else None,
            # set when the order already carries an upfront condition (return-trip bookings)
            "upfront_percent": o.upfront_percent or 0,
        })

    return {"pending_jobs": jobs}


class AcceptJobBody(BaseModel):
    # % of the fee the driver wants before pickup. > 0 turns "Accept" into an offer at the same
    # price that the sender accepts (or declines) — the driver can't impose it unilaterally.
    upfront_percent: Optional[int] = Field(None, ge=0, le=100)


@router.post("/api/driver/jobs/{order_id}/accept")
async def accept_job(
    order_id: str,
    body: Optional[AcceptJobBody] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Driver accepts an offer. First accept wins (atomic conditional update).
    With upfront_percent > 0 the sender must agree first (sent as an offer at the current price)."""
    from services import upfront as upfront_rules
    upfront = upfront_rules.normalize(body.upfront_percent) if body else None
    if upfront:
        order = await db.get(Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order.upfront_percent and upfront == order.upfront_percent:
            upfront = None                       # already part of the deal (e.g. return trip)
    if upfront:
        from routers.negotiation import start_or_counter_negotiation
        res = await start_or_counter_negotiation(
            order_id, NegotiationOfferRequest(price=float(order.delivery_fee or order.total_price or 0),
                                              upfront_percent=upfront), user, db)
        return {**res, "message": "Sent to the sender — the job is yours once they agree to the upfront payment",
                "status": "awaiting_sender"}
    order = await claim_order(db, order_id=order_id, driver=user)
    return {"message": "Job accepted", "status": "accepted", "tracking_code": order.tracking_code}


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
    order.upfront_amount = None
    order.upfront_paid_at = None
    if not order.return_trip_id:
        order.upfront_percent = None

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
    from services.commission import refund_commission
    await refund_commission(order, db, reason="released before pickup")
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
    await close_negotiations(db, order_id, driver_id=user.id, status="declined")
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
