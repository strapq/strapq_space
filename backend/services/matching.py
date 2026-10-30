# /app/backend/services/matching.py
# Intelligent driver matching engine — proximity-based scoring with availability filtering.
#
# Scoring formula (total = 1.0):
#   proximity  × 0.40  — closer to pickup = higher score
#   rating     × 0.25  — driver's average star rating (0-5 normalized)
#   trust_tier × 0.20  — newbie=0.1, diamond=1.0
#   completion × 0.15  — trips completed / trips offered (min 10 trips for reliability)
#
# Filters (hard requirements):
#   - driver_status = "online" (not busy, not offline)
#   - verification_status = "verified"
#   - driver_onboarding_complete = True
#   - Has asset matching order vehicle type
#   - In the same city as the pickup (reverse-geocoded, see services/geo_city.py)
#   - Within max_radius_km (default 50km)
#
# Dispatch model (fill_offers):
#   The top 3 ranked drivers are offered the job at the same time; first to
#   accept wins. Whenever a slot frees up (driver rejects, merchant removes a
#   driver, driver goes offline) the next-best driver in the city is offered,
#   so the merchant always sees up to 3 live recommendations.

import logging
from typing import Optional
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, and_, or_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Asset, Order, DriverTrip, OrderOffer
from dependencies import calculate_distance
from services.geo_city import match_city_keys

logger = logging.getLogger("strapq")

# Number of simultaneous live offers per order
OFFER_TARGET = 3

# ── Weight configuration ──
WEIGHTS = {
    "proximity": 0.40,
    "rating": 0.25,
    "trust_tier": 0.20,
    "completion": 0.15,
}

# Trust tier → normalized score (0-1)
TIER_SCORES = {
    "newbie": 0.10,
    "bronze": 0.25,
    "silver": 0.40,
    "gold": 0.55,
    "platinum": 0.70,
    "emerald": 0.85,
    "diamond": 1.00,
}

# Vehicle type mapping: order type → compatible asset types
DELIVERY_ASSET_TYPES = {"truck", "minivan", "bike", "drone", "tanker", "car", "van", "bus", "bicycle",
                        "motorcycle", "tricycle", "reefer_truck"}  # = services.vehicle_class.VEHICLE_TYPES

# Max radius for matching (km). Drivers beyond this are excluded.
DEFAULT_MAX_RADIUS_KM = 50

# Location staleness: ignore drivers whose location is older than this
LOCATION_STALE_MINUTES = 30

# Minimum trips before completion_rate is meaningful (below this, default to 0.5)
MIN_TRIPS_FOR_COMPLETION = 10


async def find_eligible_drivers(
    pickup_lat: float,
    pickup_lng: float,
    order_type: str = "delivery",
    is_instant: bool = True,
    vehicle_types: list[str] | None = None,
    state: str | None = None,
    city_keys: set[str] | None = None,
    max_radius_km: float = DEFAULT_MAX_RADIUS_KM,
    exclude_driver_ids: list[str] | None = None,
    limit: int = 10,
    db: AsyncSession = None,
) -> list[dict]:
    """
    Find and score eligible drivers for an order.

    Returns a ranked list of driver dicts sorted by score (highest first):
    [
        {
            "driver_id": "...",
            "full_name": "...",
            "rating": 4.7,
            "trust_tier": "gold",
            "distance_km": 3.2,
            "eta_minutes": 8,
            "score": 0.87,
            "score_breakdown": {"proximity": 0.38, "rating": 0.23, ...},
            "vehicle": {"type": "bike", "make": "Bajaj", "plate": "LAG-123"},
            "asset_id": "...",
        },
        ...
    ]
    """
    if not db:
        raise ValueError("Database session required")

    if pickup_lat is None or pickup_lng is None:
        logger.warning("Cannot match drivers without pickup coordinates")
        return []

    # Staleness cutoff — only consider drivers with recent location
    stale_cutoff = datetime.now(timezone.utc) - timedelta(minutes=LOCATION_STALE_MINUTES)

    # ── Step 1: Query eligible drivers ──
    # For instant deliveries: only "online" drivers
    # For scheduled/flexible: include "away" drivers too
    eligible_statuses = ["online"]
    if not is_instant:
        eligible_statuses.append("away")

    driver_query = (
        select(User)
        .where(
            and_(
                User.driver_status.in_(eligible_statuses),
                User.verification_status == "verified",
                User.driver_onboarding_complete == True,
                User.current_lat.isnot(None),
                User.current_lng.isnot(None),
                User.last_location_at >= stale_cutoff,
                # Include both independent and managed drivers (open marketplace)
                or_(
                    User.active_role == "driver",
                    and_(User.active_role == "provider", User.offers_transportation == True),
                ),
            )
        )
    )

    # City scoping keeps the candidate set small and relevant. When the pickup
    # city can't be resolved at all, fall back to the coarser state filter.
    if city_keys:
        driver_query = driver_query.where(User.current_city_key.in_(list(city_keys)))
    elif state:
        driver_query = driver_query.where(
            or_(User.state == state, User.state.is_(None))  # Include drivers with no state set
        )

    # Exclude already-rejected or already-offered drivers
    if exclude_driver_ids:
        driver_query = driver_query.where(User.id.notin_(exclude_driver_ids))

    result = await db.execute(driver_query)
    candidates = result.scalars().all()

    if not candidates:
        logger.info("No eligible online drivers found for matching")
        return []

    # ── Step 2: For each candidate, find a matching asset ──
    scored = []

    for driver in candidates:
        # Get driver's assets that match the order type
        asset_query = select(Asset).where(
            and_(
                Asset.owner_id == driver.id,
                Asset.status == "available",
            )
        )

        if order_type == "delivery":
            target_types = vehicle_types or list(DELIVERY_ASSET_TYPES)
            asset_query = asset_query.where(Asset.asset_type.in_(target_types))

        asset_result = await db.execute(asset_query.limit(1))
        asset = asset_result.scalar_one_or_none()

        if not asset:
            continue  # Driver has no matching available asset

        # ── Step 3: Calculate distance ──
        distance = calculate_distance(
            pickup_lat, pickup_lng,
            driver.current_lat, driver.current_lng
        )

        if distance > max_radius_km:
            continue  # Too far

        # ── Step 4: Score the driver ──
        scores = _calculate_scores(driver, distance, max_radius_km)

        total_score = sum(scores.values())

        # Estimated arrival (rough: 25 km/h average in Nigerian traffic)
        eta_minutes = max(1, int((distance / 25) * 60))

        scored.append({
            "driver_id": driver.id,
            "full_name": driver.full_name,
            "phone": driver.phone,
            "rating": driver.rating or 0,
            "total_ratings": driver.total_ratings or 0,
            "trust_tier": driver.trust_tier or "newbie",
            "total_trips": driver.total_trips or 0,
            "distance_km": round(distance, 2),
            "eta_minutes": eta_minutes,
            "score": round(total_score, 4),
            "score_breakdown": {k: round(v, 4) for k, v in scores.items()},
            "vehicle": {
                "type": asset.asset_type,
                "make": asset.vehicle_make or driver.vehicle_make,
                "model": asset.vehicle_model or driver.vehicle_model_name,
                "plate": asset.registration_number or driver.vehicle_plate,
                "color": driver.vehicle_color,
            },
            "asset_id": asset.id,
            "driver_type": driver.driver_type or "independent",
            "company_id": driver.company_id,
        })

    # ── Step 5: Sort by score descending ──
    scored.sort(key=lambda x: x["score"], reverse=True)

    return scored[:limit]


def _calculate_scores(driver, distance_km: float, max_radius_km: float) -> dict:
    """Calculate individual weighted scores for a driver."""

    # 1. Proximity score: inversely proportional to distance
    #    At 0 km → 1.0, at max_radius → 0.0
    proximity_raw = max(0, 1.0 - (distance_km / max_radius_km))
    proximity_score = proximity_raw * WEIGHTS["proximity"]

    # 2. Rating score: normalize 0-5 to 0-1
    rating_raw = min((driver.rating or 0) / 5.0, 1.0)
    rating_score = rating_raw * WEIGHTS["rating"]

    # 3. Trust tier score
    tier_raw = TIER_SCORES.get(driver.trust_tier or "newbie", 0.1)
    tier_score = tier_raw * WEIGHTS["trust_tier"]

    # 4. Completion rate: trips completed / total trips offered
    total_trips = driver.total_trips or 0
    total_ratings = driver.total_ratings or 0
    if total_trips >= MIN_TRIPS_FOR_COMPLETION:
        # Use completed trips / total trips as proxy
        # total_ratings ≈ completed trips (you only rate completed ones)
        completion_raw = min(total_ratings / total_trips, 1.0) if total_trips > 0 else 0.5
    else:
        completion_raw = 0.5  # Default for new drivers
    completion_score = completion_raw * WEIGHTS["completion"]

    return {
        "proximity": proximity_score,
        "rating": rating_score,
        "trust_tier": tier_score,
        "completion": completion_score,
    }


def public_driver_view(d: dict) -> dict:
    """Strip contact details from a match result before showing it pre-acceptance."""
    return {k: v for k, v in d.items() if k not in ("phone", "company_id")}


def _record_exclusions(order: Order, driver_ids: list[str], existing: set[str], db: AsyncSession, reason: str):
    """Persist merchant-removed drivers so later refills never offer them this order."""
    now = datetime.now(timezone.utc)
    for driver_id in dict.fromkeys(driver_ids or []):
        if driver_id and driver_id not in existing:
            db.add(OrderOffer(
                order_id=order.id, driver_id=driver_id, status="removed",
                reason=reason, offered_at=now, responded_at=now,
            ))
            existing.add(driver_id)


async def fill_offers(
    order: Order,
    db: AsyncSession,
    target: int = OFFER_TARGET,
    exclude_driver_ids: list[str] | None = None,
    notify: bool = True,
) -> dict:
    """
    Top up an order to `target` live offers with the best-ranked available
    drivers in the pickup city. Safe to call repeatedly (idempotent when full).

    Returns {"new": [driver dicts offered now], "active_count": int, "city": str|None}
    """
    from dependencies import notify_user

    if order.job_accepted_at or order.status in ("cancelled", "delivered", "completed"):
        return {"new": [], "active_count": 0, "city": None}

    if order.pickup_lat is None or order.pickup_lng is None:
        logger.warning(f"Order {order.id} has no pickup coordinates — cannot dispatch")
        return {"new": [], "active_count": 0, "city": None}

    rows = await db.execute(select(OrderOffer).where(OrderOffer.order_id == order.id))
    offers = list(rows.scalars().all())
    already = {o.driver_id for o in offers}

    if exclude_driver_ids:
        _record_exclusions(order, exclude_driver_ids, already, db, reason="removed_by_merchant")

    active = [o for o in offers if o.status == "offered"]
    need = max(0, target - len(active))

    city_keys, city = await match_city_keys(order.pickup_lat, order.pickup_lng, order.pickup_city)

    now = datetime.now(timezone.utc)
    new_drivers: list[dict] = []

    if need:
        drivers = await find_eligible_drivers(
            pickup_lat=order.pickup_lat,
            pickup_lng=order.pickup_lng,
            order_type=order.order_type or "delivery",
            is_instant=order.is_instant if order.is_instant is not None else True,
            state=order.pickup_state,
            city_keys=city_keys or None,
            exclude_driver_ids=list(already),
            limit=need,
            db=db,
        )
        next_rank = max((o.rank or 0 for o in offers), default=0) + 1
        for d in drivers:
            offer = OrderOffer(
                order_id=order.id,
                driver_id=d["driver_id"],
                asset_id=d["asset_id"],
                status="offered",
                rank=next_rank,
                score=d["score"],
                distance_km=d["distance_km"],
                eta_minutes=d["eta_minutes"],
                offered_at=now,
            )
            db.add(offer)
            active.append(offer)
            new_drivers.append(d)
            next_rank += 1

    # Keep legacy fields in sync for code that still reads them
    order.assigned_assets = [o.asset_id for o in active if o.asset_id]
    if active:
        order.status = "dispatched"
        order.job_offered_at = order.job_offered_at or now
    elif order.status == "dispatched":
        order.status = "pending"

    try:
        await db.commit()
    except IntegrityError:
        # A concurrent refill offered the same driver first — the other call wins.
        await db.rollback()
        logger.info(f"Concurrent offer refill on order {order.id}; skipped")
        return {"new": [], "active_count": len(active) - len(new_drivers), "city": city}

    if notify:
        for d in new_drivers:
            try:
                await notify_user(
                    d["driver_id"],
                    "🚚 New Job Available!",
                    f"Delivery job {order.tracking_code} — {d['distance_km']}km away, "
                    f"ETA {d['eta_minutes']} min. Accept now!",
                    "/driver",
                    db,
                )
            except Exception as e:
                logger.error(f"Failed to notify driver {d['driver_id']}: {e}")

    if new_drivers:
        logger.info(
            f"Order {order.id}: offered to {len(new_drivers)} new driver(s) in {city or 'unknown city'} "
            f"({len(active)}/{target} live)"
        )

    return {"new": new_drivers, "active_count": len(active), "city": city}


async def expire_driver_offers(driver_id: str, db: AsyncSession, reason: str = "driver_offline") -> int:
    """Withdraw a driver's open offers (e.g. they went offline) and refill those orders."""
    rows = await db.execute(
        select(OrderOffer).where(and_(OrderOffer.driver_id == driver_id, OrderOffer.status == "offered"))
    )
    offers = rows.scalars().all()
    if not offers:
        return 0

    now = datetime.now(timezone.utc)
    order_ids = set()
    for o in offers:
        o.status = "expired"
        o.reason = reason
        o.responded_at = now
        order_ids.add(o.order_id)
    await db.commit()

    orders = (await db.execute(select(Order).where(Order.id.in_(order_ids)))).scalars().all()
    for order in orders:
        await fill_offers(order, db)
    return len(offers)


async def serialize_order_offers(order: Order, db: AsyncSession) -> dict:
    """Merchant-facing view of an order's live recommendations and offer history."""
    rows = await db.execute(
        select(OrderOffer, User, Asset)
        .join(User, User.id == OrderOffer.driver_id)
        .outerjoin(Asset, Asset.id == OrderOffer.asset_id)
        .where(OrderOffer.order_id == order.id)
        .order_by(OrderOffer.rank.asc().nullslast(), OrderOffer.offered_at.asc())
    )

    active, history, accepted = [], [], None
    for offer, driver, asset in rows.all():
        item = {
            "offer_id": offer.id,
            "status": offer.status,
            "rank": offer.rank,
            "score": offer.score,
            "distance_km": offer.distance_km,
            "eta_minutes": offer.eta_minutes,
            "reason": offer.reason,
            "offered_at": offer.offered_at.isoformat() if offer.offered_at else None,
            "responded_at": offer.responded_at.isoformat() if offer.responded_at else None,
            "driver": {
                "id": driver.id,
                "full_name": driver.full_name,
                "rating": driver.rating or 0,
                "total_ratings": driver.total_ratings or 0,
                "trust_tier": driver.trust_tier or "newbie",
                "total_trips": driver.total_trips or 0,
                "city": driver.current_city,
                # Contact details only once the driver has committed to the job
                "phone": driver.phone if offer.status == "accepted" else None,
            },
            "vehicle": {
                "type": asset.asset_type if asset else driver.vehicle_type,
                "make": (asset.vehicle_make if asset else None) or driver.vehicle_make,
                "model": (asset.vehicle_model if asset else None) or driver.vehicle_model_name,
                "plate": (asset.registration_number if asset else None) or driver.vehicle_plate,
                "color": driver.vehicle_color,
            },
        }
        if offer.status == "offered":
            active.append(item)
        elif offer.status == "accepted":
            accepted = item
        else:
            history.append(item)

    _, city = await match_city_keys(order.pickup_lat, order.pickup_lng, order.pickup_city)

    return {
        "order_id": order.id,
        "tracking_code": order.tracking_code,
        "order_status": order.status,
        "city": city,
        "target": OFFER_TARGET,
        "active_count": len(active),
        "active": active,
        "accepted": accepted,
        "history": history,
    }


async def auto_dispatch_order(
    order: Order,
    db: AsyncSession,
    max_drivers: int = OFFER_TARGET,
    exclude_driver_ids: list[str] | None = None,
) -> list[dict]:
    """Backwards-compatible wrapper around fill_offers(). Returns newly offered drivers."""
    result = await fill_offers(order, db, target=max_drivers, exclude_driver_ids=exclude_driver_ids)
    return result["new"]


async def get_driver_trip_stats(driver_id: str, db: AsyncSession) -> dict:
    """Get trip statistics for a driver (for matching + analytics)."""

    completed = await db.execute(
        select(func.count()).select_from(DriverTrip).where(
            and_(DriverTrip.driver_id == driver_id, DriverTrip.status == "completed")
        )
    )
    completed_count = completed.scalar() or 0

    cancelled = await db.execute(
        select(func.count()).select_from(DriverTrip).where(
            and_(DriverTrip.driver_id == driver_id, DriverTrip.status == "cancelled")
        )
    )
    cancelled_count = cancelled.scalar() or 0

    total_distance = await db.execute(
        select(func.coalesce(func.sum(DriverTrip.distance_km), 0)).where(
            and_(DriverTrip.driver_id == driver_id, DriverTrip.status == "completed")
        )
    )
    distance = total_distance.scalar() or 0

    total_earnings = await db.execute(
        select(func.coalesce(func.sum(DriverTrip.earnings), 0)).where(
            and_(DriverTrip.driver_id == driver_id, DriverTrip.status == "completed")
        )
    )
    earnings = total_earnings.scalar() or 0

    total = completed_count + cancelled_count

    return {
        "total_trips": total,
        "completed": completed_count,
        "cancelled": cancelled_count,
        "completion_rate": round(completed_count / total, 2) if total > 0 else 0,
        "total_distance_km": round(distance, 1),
        "total_earnings": round(earnings, 2),
    }
