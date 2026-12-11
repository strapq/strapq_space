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
#   - Within the expanding search radius: 100 m → 500 m → 1 km → 5 km
#     (config.MATCH_RADIUS_TIERS_KM; nearest ring with drivers wins)
#   - Has an available vehicle of ANY requested type (multi-select) meeting size/seat needs
#   - Independent drivers: wallet covers max(DRIVER_MIN_WALLET_BALANCE, 2% commission)
#     when the caller passes min_wallet_balance (managed drivers / providers exempt)
#
# Dispatch model (fill_offers):
#   The top 3 ranked drivers are offered the job at the same time; first to
#   accept wins. Whenever a slot frees up (driver rejects, merchant removes a
#   driver, driver goes offline) the next-best driver in the city is offered,
#   so the merchant always sees up to 3 live recommendations.
#
# Logistics-company orders (order.assigned_partner_id set) are offered only to
# that company's drivers: managed drivers (company_id == partner.user_id) plus
# the company owner if they drive themselves.

import logging
from typing import Optional
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, and_, or_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Asset, Order, DriverTrip, OrderOffer, LogisticsPartner, PriceNegotiation
from dependencies import calculate_distance
from services.geo_city import match_city_keys
from services.job_claim import close_negotiations, ACTIVE_NEGOTIATION_STATUSES
from services import negotiation as negotiation_rules
from services import fms
from services.vehicle_class import VEHICLE_TYPES, meets_requirement, compatible_types, compatible_types_for, order_vehicle_types
from services.commission import required_wallet_balance, is_independent_wallet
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

# Vehicle type mapping: order type → compatible asset types (single source: services.vehicle_class)
DELIVERY_ASSET_TYPES = set(VEHICLE_TYPES)

# Expanding-radius search (km): 100 m → 500 m → 1 km → 5 km by default (config.MATCH_RADIUS_TIERS_KM).
# The nearest ring that has drivers wins; a wider ring is only searched when the
# inner rings can't fill the offer slots. Drivers beyond the last ring are never matched.
from config import MATCH_RADIUS_TIERS_KM, MATCH_LOCATION_STALE_MINUTES, BOARD_MAX_OFFERS  # noqa: E402
from services.job_view import closes_at  # noqa: E402

# Kept for callers that still pass/compare it: the outermost ring.
DEFAULT_MAX_RADIUS_KM = MATCH_RADIUS_TIERS_KM[-1]

# Location staleness: ignore drivers whose location is older than this
LOCATION_STALE_MINUTES = MATCH_LOCATION_STALE_MINUTES

# Minimum trips before completion_rate is meaningful (below this, default to 0.5)
MIN_TRIPS_FOR_COMPLETION = 10

_KM_PER_DEG_LAT = 111.32


def radius_tiers(max_radius_km: float | None = None, tiers: list[float] | None = None) -> list[float]:
    """The rings to search, smallest first. max_radius_km caps them (a ring at the cap is added)."""
    rings = sorted(set(tiers or MATCH_RADIUS_TIERS_KM))
    if max_radius_km:
        rings = [r for r in rings if r < max_radius_km] + [float(max_radius_km)]
    return rings


def bounding_box(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    """(min_lat, max_lat, min_lng, max_lng) of a square around a point — an index-friendly
    pre-filter; the exact (haversine) distance is checked afterwards."""
    import math
    dlat = radius_km / _KM_PER_DEG_LAT
    dlng = radius_km / (_KM_PER_DEG_LAT * max(math.cos(math.radians(lat)), 0.01))
    return lat - dlat, lat + dlat, lng - dlng, lng + dlng


_DRIVER_COLS = (
    User.id, User.full_name, User.phone, User.rating, User.total_ratings, User.trust_tier,
    User.total_trips, User.current_lat, User.current_lng, User.driver_type, User.company_id,
    User.wallet_balance, User.max_debt_allowed, User.vehicle_make, User.vehicle_model_name,
    User.vehicle_plate, User.vehicle_color, User.vehicle_fuel_type,
)
_ASSET_COLS = (
    Asset.id, Asset.owner_id, Asset.asset_type, Asset.size_class, Asset.seat_count,
    Asset.vehicle_make, Asset.vehicle_model, Asset.registration_number, Asset.fuel_type,
)


def ring_for(distance_km: float, rings: list[float]) -> float | None:
    """Smallest ring that contains the distance (None = outside every ring)."""
    return next((r for r in rings if distance_km <= r), None)


async def search_drivers(
    pickup_lat: float,
    pickup_lng: float,
    order_type: str = "delivery",
    is_instant: bool = True,
    vehicle_types: list[str] | None = None,
    state: str | None = None,          # unused: the radius search replaces city/state scoping
    city_keys: set[str] | None = None,  # unused: kept so older callers keep working
    max_radius_km: float | None = None,
    exclude_driver_ids: list[str] | None = None,
    limit: int = 10,
    db: AsyncSession = None,
    company_user_id: str | None = None,
    min_vehicle_size: str | None = None,
    min_seats: int | None = None,
    min_wallet_balance: float | None = None,
    radius_tiers_km: list[float] | None = None,
) -> dict:
    """
    Expanding-radius driver search around the pickup.

    1. ONE indexed query loads eligible drivers inside the bounding box of the largest ring
       (online, verified, onboarded, fresh GPS, right role / company, not excluded).
    2. ONE query loads their available vehicles of the requested type(s) — `vehicle_types`
       is a multi-select (any of them qualifies), None = any vehicle — and the vehicle must
       meet the size / seat requirement.
    3. Exact distance per driver; rings are tried smallest first (100 m, 500 m, 1 km, 5 km):
       the search stops at the first ring holding at least `limit` drivers, or at the last ring.
    4. Ranking: nearer ring first, then score (proximity, rating, trust tier, completion).

    Returns {"drivers": [...], "radius_km": ring reached (None if nobody found),
             "rings_km": [...], "searched_km": rings actually searched}.
    """
    if not db:
        raise ValueError("Database session required")
    rings = radius_tiers(max_radius_km, radius_tiers_km)
    empty = {"drivers": [], "radius_km": None, "rings_km": rings, "searched_km": rings}

    if pickup_lat is None or pickup_lng is None:
        logger.warning("Cannot match drivers without pickup coordinates")
        return empty

    stale_cutoff = datetime.now(timezone.utc) - timedelta(minutes=LOCATION_STALE_MINUTES)

    # For instant deliveries: only "online" drivers. Scheduled/flexible: "away" too.
    eligible_statuses = ["online"]
    if not is_instant:
        eligible_statuses.append("away")

    min_lat, max_lat, min_lng, max_lng = bounding_box(pickup_lat, pickup_lng, rings[-1])
    wanted_types = (vehicle_types or list(DELIVERY_ASSET_TYPES)) if order_type == "delivery" else None
    # Only the columns matching + scoring need (plain rows, not ORM entities): avoids pulling
    # ~100 user columns incl. encrypted KYC fields, and doesn't pollute the session identity map.
    driver_query = (
        select(*_DRIVER_COLS)
        .where(
            and_(
                User.driver_status.in_(eligible_statuses),
                # Bounding box first: served by ix_users_driver_geo on Supabase
                User.current_lat.between(min_lat, max_lat),
                User.current_lng.between(min_lng, max_lng),
                User.verification_status == "verified",
                User.driver_onboarding_complete == True,  # noqa: E712
                User.last_location_at >= stale_cutoff,
                # FMS-only drivers have no app — their company's system dispatches them
                User.fms_only.isnot(True),
                # Independent and managed drivers (open marketplace)
                or_(
                    User.active_role == "driver",
                    and_(User.active_role == "provider", User.offers_transportation == True),  # noqa: E712
                ),
            )
        )
    )
    if exclude_driver_ids:
        driver_query = driver_query.where(User.id.notin_(exclude_driver_ids))
    # Logistics-company order: only that company's own drivers (and the owner)
    if company_user_id:
        driver_query = driver_query.where(or_(User.company_id == company_user_id, User.id == company_user_id))
    # Vehicle type filter in SQL: drivers without an available vehicle of a wanted type are never loaded
    if wanted_types:
        driver_query = driver_query.where(User.id.in_(
            select(Asset.owner_id).where(and_(Asset.status == "available", Asset.asset_type.in_(wanted_types)))
        ))

    candidates = []
    for driver in (await db.execute(driver_query)).all():
        # Independent drivers must be able to cover the wallet rule to accept
        if (min_wallet_balance is not None and is_independent_wallet(driver)
                and (driver.wallet_balance or 0) < min_wallet_balance):
            continue
        distance = calculate_distance(pickup_lat, pickup_lng, driver.current_lat, driver.current_lng)
        if distance <= rings[-1]:
            candidates.append((driver, distance))
    if not candidates:
        logger.info("No eligible drivers within %.1f km of the pickup", rings[-1])
        return empty

    # Vehicles for all candidates in one query (no per-driver round trips)
    asset_query = select(*_ASSET_COLS).where(and_(
        Asset.owner_id.in_([d.id for d, _ in candidates]),
        Asset.status == "available",
    ))
    if wanted_types:
        asset_query = asset_query.where(Asset.asset_type.in_(wanted_types))
    by_owner: dict[str, list] = {}
    for a in (await db.execute(asset_query.order_by(Asset.created_at))).all():
        by_owner.setdefault(a.owner_id, []).append(a)

    found = []
    for driver, distance in candidates:
        # A driver may own several vehicles: take the first that meets the order's
        # size / seat requirement (a keke must never get a truck job).
        asset = next((a for a in by_owner.get(driver.id, [])
                      if meets_requirement(a.size_class, a.seat_count, min_vehicle_size, min_seats)), None)
        if asset:
            found.append((driver, distance, asset))
    if not found:
        return empty

    # Expand ring by ring until the slots are filled (or the last ring is reached)
    radius = rings[-1]
    searched = []
    for r in rings:
        searched.append(r)
        if sum(1 for _, dist, _ in found if dist <= r) >= limit:
            radius = r
            break
    in_reach = [(d, dist, a) for d, dist, a in found if dist <= radius]
    if not in_reach:
        return {**empty, "searched_km": searched}
    if radius == rings[-1]:
        # Report the smallest ring that actually holds everyone we return
        radius = ring_for(max(dist for _, dist, _ in in_reach), rings) or radius

    scored = []
    for driver, distance, asset in in_reach:
        scores = _calculate_scores(driver, distance, radius)
        ring = ring_for(distance, rings)
        scored.append({
            "driver_id": driver.id,
            "full_name": driver.full_name,
            "phone": driver.phone,
            "rating": driver.rating or 0,
            "total_ratings": driver.total_ratings or 0,
            "trust_tier": driver.trust_tier or "newbie",
            "total_trips": driver.total_trips or 0,
            "distance_km": round(distance, 2),
            "distance_m": int(round(distance * 1000)),
            "search_ring_km": ring,
            # Rough ETA: 25 km/h average in Nigerian traffic
            "eta_minutes": max(1, int((distance / 25) * 60)),
            "score": round(sum(scores.values()), 4),
            "score_breakdown": {k: round(v, 4) for k, v in scores.items()},
            "vehicle": {
                "type": asset.asset_type,
                "make": asset.vehicle_make or driver.vehicle_make,
                "model": asset.vehicle_model or driver.vehicle_model_name,
                "plate": asset.registration_number or driver.vehicle_plate,
                "color": driver.vehicle_color,
                "fuel_type": asset.fuel_type or driver.vehicle_fuel_type,
            },
            "asset_id": asset.id,
            "driver_type": driver.driver_type or "independent",
            "company_id": driver.company_id,
        })

    # Nearer ring first; within a ring the best score wins
    scored.sort(key=lambda x: (x["search_ring_km"], -x["score"]))
    return {"drivers": scored[:limit], "radius_km": radius, "rings_km": rings, "searched_km": searched}


async def find_eligible_drivers(*args, **kwargs) -> list[dict]:
    """
    Ranked list of drivers for an order (see search_drivers for the radius rules).

    [{"driver_id", "full_name", "rating", "trust_tier", "distance_km", "distance_m",
      "search_ring_km", "eta_minutes", "score", "score_breakdown", "vehicle", "asset_id", ...}]
    """
    return (await search_drivers(*args, **kwargs))["drivers"]


def _calculate_scores(driver, distance_km: float, max_radius_km: float) -> dict:
    """Calculate individual weighted scores for a driver."""

    # 1. Proximity score: inversely proportional to distance
    #    At 0 km → 1.0, at the edge of the search ring → 0.0
    proximity_raw = max(0, 1.0 - (distance_km / max_radius_km)) if max_radius_km else 0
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


async def partner_company_user_id(order_or_partner_id, db: AsyncSession) -> tuple[str | None, LogisticsPartner | None]:
    """(company owner user_id, partner) for an order's carrier, or (None, None) for open marketplace."""
    partner_id = getattr(order_or_partner_id, "assigned_partner_id", order_or_partner_id)
    if not partner_id:
        return None, None
    partner = await db.get(LogisticsPartner, partner_id)
    return (partner.user_id if partner else None), partner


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

    company_user_id, partner = await partner_company_user_id(order, db)
    has_coords = order.pickup_lat is not None and order.pickup_lng is not None
    if not has_coords and not fms.sends_to_fms(partner):
        logger.warning(f"Order {order.id} has no pickup coordinates — cannot dispatch")
        return {"new": [], "active_count": 0, "city": None}

    rows = await db.execute(select(OrderOffer).where(OrderOffer.order_id == order.id))
    offers = list(rows.scalars().all())
    already = {o.driver_id for o in offers}

    if exclude_driver_ids:
        _record_exclusions(order, exclude_driver_ids, already, db, reason="removed_by_merchant")

    active = [o for o in offers if o.status == "offered"]

    city_keys, city = (await match_city_keys(order.pickup_lat, order.pickup_lng, order.pickup_city)
                       if has_coords else (set(), order.pickup_city))

    now = datetime.now(timezone.utc)
    new_drivers: list[dict] = []
    radius_km = None
    first_offer = order.job_offered_at is None
    fee = order.delivery_fee or order.total_price or 0
    min_wallet = required_wallet_balance(fee) if fee and float(fee) > 0 else None
    audience = (getattr(order, "delivery_audience", None) or "general").lower()
    is_later = order.is_instant is False
    next_rank = max((o.rank or 0 for o in offers), default=0) + 1

    def _add_offer(d: dict):
        nonlocal next_rank
        offer = OrderOffer(
            order_id=order.id, driver_id=d["driver_id"], asset_id=d.get("asset_id"), status="offered",
            rank=next_rank, score=d.get("score"), distance_km=d.get("distance_km"),
            eta_minutes=d.get("eta_minutes"), offered_at=now,
        )
        db.add(offer)
        active.append(offer)
        new_drivers.append(d)
        already.add(d["driver_id"])
        next_rank += 1

    # 1. The sender's own saved drivers ("My Drivers" / "Both"): offered directly, wherever they are
    if audience in ("my_drivers", "both") and getattr(order, "target_driver_ids", None) and fms.offers_in_app(partner):
        for d in await saved_driver_candidates(order, db, exclude=already, min_wallet_balance=min_wallet):
            _add_offer(d)
    need = 0 if (is_later or audience == "my_drivers") else max(0, target - len(active)) if has_coords else 0

    # 2. Nearby drivers (instant only). own_system carriers dispatch from their FMS — no in-app offers
    if need and fms.offers_in_app(partner):
        search = await search_drivers(
            pickup_lat=order.pickup_lat,
            pickup_lng=order.pickup_lng,
            order_type=order.order_type or "delivery",
            is_instant=order.is_instant if order.is_instant is not None else True,
            exclude_driver_ids=list(already),
            limit=need,
            db=db,
            company_user_id=company_user_id,
            # Multi-select: a rider with ANY of the requested vehicles qualifies
            vehicle_types=compatible_types_for(order_vehicle_types(order)),
            min_vehicle_size=order.vehicle_size,
            min_seats=order.min_seats,
            # Don't offer to independent drivers who couldn't accept (wallet rule)
            min_wallet_balance=min_wallet,
        )
        radius_km = search["radius_km"]
        for d in search["drivers"]:
            _add_offer(d)

    # Keep legacy fields in sync for code that still reads them
    order.assigned_assets = [o.asset_id for o in active if o.asset_id]
    if active or fms.sends_to_fms(partner):
        # With an FMS the job is live at the carrier even before any app driver sees it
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
        return {"new": [], "active_count": len(active) - len(new_drivers), "city": city, "radius_km": None}

    if first_offer and order.job_offered_at and fms.sends_to_fms(partner):
        await fms.fire_job_event(db, order, "job.offered", partner)

    if notify:
        sender_first = None
        if any(d.get("is_saved_driver") for d in new_drivers):
            sender = await db.get(User, order.merchant_id)
            sender_first = ((sender.full_name or sender.business_name or "A customer").split() or ["A customer"])[0] if sender else "A customer"
        for d in new_drivers:
            try:
                if d.get("is_saved_driver"):
                    when = f"for {order.preferred_date}" if is_later and order.preferred_date else "now"
                    title, body = ("📩 Request from your customer",
                                   f"{sender_first} sent you a delivery request {when} "
                                   f"({order.pickup_city or 'pickup'} → {order.delivery_city or 'drop-off'}). Send your offer!")
                else:
                    title, body = ("🚚 New Job Available!",
                                   f"Delivery job {order.tracking_code} — {d['distance_km']}km away, "
                                   f"ETA {d['eta_minutes']} min. Accept now!")
                await notify_user(d["driver_id"], title, body, "/driver", db)
            except Exception as e:
                logger.error(f"Failed to notify driver {d['driver_id']}: {e}")

    if new_drivers:
        logger.info(
            f"Order {order.id}: offered to {len(new_drivers)} new driver(s) in {city or 'unknown city'} "
            f"({len(active)}/{target} live, within {radius_km} km)"
        )

    return {"new": new_drivers, "active_count": len(active), "city": city, "radius_km": radius_km}


async def saved_driver_candidates(order_or_data, db: AsyncSession, *, sender_id: str | None = None,
                                  exclude: set[str] | None = None,
                                  min_wallet_balance: float | None = None) -> list[dict]:
    """The sender's chosen saved drivers ('My Drivers') who can take the job, in the same dict
    shape as search_drivers results (+ is_saved_driver / preferred_name). Distance is not a
    filter — the sender picked them — but is reported when the driver has a GPS fix."""
    from models import SavedDriver
    ids = [i for i in dict.fromkeys(getattr(order_or_data, "target_driver_ids", None) or []) if i not in (exclude or set())]
    sender_id = sender_id or getattr(order_or_data, "merchant_id", None)
    if not ids or not sender_id:
        return []
    pick = getattr(order_or_data, "pickup_lat", None), getattr(order_or_data, "pickup_lng", None)
    if pick[0] is None and getattr(order_or_data, "pickup_location", None) is not None:
        pick = order_or_data.pickup_location.lat, order_or_data.pickup_location.lng
    wanted = compatible_types_for(order_vehicle_types(order_or_data))

    rows = (await db.execute(
        select(SavedDriver.preferred_name, *_DRIVER_COLS)
        .join(User, User.id == SavedDriver.driver_id)
        .where(and_(SavedDriver.sender_id == sender_id, SavedDriver.driver_id.in_(ids),
                    User.verification_status == "verified", User.driver_onboarding_complete == True))  # noqa: E712
    )).all()
    if not rows:
        return []
    asset_q = select(*_ASSET_COLS).where(and_(Asset.owner_id.in_([r.id for r in rows]), Asset.status == "available"))
    if wanted:
        asset_q = asset_q.where(Asset.asset_type.in_(wanted))
    assets: dict[str, list] = {}
    for a in (await db.execute(asset_q.order_by(Asset.created_at))).all():
        assets.setdefault(a.owner_id, []).append(a)

    out = []
    for r in rows:
        asset = next((a for a in assets.get(r.id, []) if meets_requirement(
            a.size_class, a.seat_count, getattr(order_or_data, "vehicle_size", None),
            getattr(order_or_data, "min_seats", None))), None)
        if not asset:
            continue          # their vehicle doesn't fit what the sender asked for
        if min_wallet_balance is not None and is_independent_wallet(r) and (r.wallet_balance or 0) < min_wallet_balance:
            continue
        dist = (calculate_distance(pick[0], pick[1], r.current_lat, r.current_lng)
                if None not in (pick[0], pick[1], r.current_lat, r.current_lng) else None)
        out.append({
            "driver_id": r.id, "full_name": r.preferred_name or r.full_name, "preferred_name": r.preferred_name,
            "rating": r.rating or 0, "total_ratings": r.total_ratings or 0,
            "trust_tier": r.trust_tier or "newbie", "total_trips": r.total_trips or 0,
            "distance_km": round(dist, 2) if dist is not None else None,
            "distance_m": int(round(dist * 1000)) if dist is not None else None,
            "eta_minutes": max(1, int((dist / 25) * 60)) if dist is not None else None,
            "score": 1.0, "search_ring_km": None, "asset_id": asset.id,
            "vehicle": {"type": asset.asset_type, "make": asset.vehicle_make or r.vehicle_make,
                        "model": asset.vehicle_model or r.vehicle_model_name,
                        "plate": asset.registration_number or r.vehicle_plate, "color": r.vehicle_color,
                        "fuel_type": asset.fuel_type or r.vehicle_fuel_type},
            "driver_type": r.driver_type or "independent", "company_id": r.company_id,
            "is_saved_driver": True,
        })
    return out


async def expire_driver_offers(driver_id: str, db: AsyncSession, reason: str = "driver_offline") -> int:
    """Withdraw a driver's open offers (e.g. they went offline) and refill those orders.
    Offers on 'Later' (board) deliveries stay live — the driver doesn't need to be online today."""
    rows = await db.execute(
        select(OrderOffer).join(Order, Order.id == OrderOffer.order_id)
        .where(and_(OrderOffer.driver_id == driver_id, OrderOffer.status == "offered",
                    or_(Order.is_instant.is_(None), Order.is_instant == True)))  # noqa: E712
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
    for oid in order_ids:
        await close_negotiations(db, oid, driver_id=driver_id)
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
    negs = (await db.execute(
        select(PriceNegotiation).where(and_(
            PriceNegotiation.order_id == order.id,
            PriceNegotiation.status.in_(ACTIVE_NEGOTIATION_STATUSES),
        ))
    )).scalars().all()
    live_negs = {n.driver_id: n for n in negs if negotiation_rules.is_live(n)}
    from models import SavedDriver
    saved = {sid: name for sid, name in (await db.execute(
        select(SavedDriver.driver_id, SavedDriver.preferred_name).where(SavedDriver.sender_id == order.merchant_id)
    )).all()}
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
                "full_name": saved.get(driver.id) or driver.full_name,
                "is_saved_driver": driver.id in saved,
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
            neg = live_negs.get(driver.id)
            item["negotiation"] = negotiation_rules.serialize(neg, "merchant")
            item["offer_price"] = float(neg.latest_price) if neg and neg.latest_price is not None else None
            active.append(item)
        elif offer.status == "accepted":
            accepted = item
        else:
            history.append(item)

    _, city = await match_city_keys(order.pickup_lat, order.pickup_lng, order.pickup_city)
    _, partner = await partner_company_user_id(order, db)

    return {
        "order_id": order.id,
        "tracking_code": order.tracking_code,
        "order_status": order.status,
        "city": city,
        "is_instant": order.is_instant is not False,
        "preferred_date": order.preferred_date,
        "date_window_end": getattr(order, "date_window_end", None),
        "closes_at": closes_at(order) if order.is_instant is False else None,
        "delivery_audience": getattr(order, "delivery_audience", None) or "general",
        "target": BOARD_MAX_OFFERS if order.is_instant is False else OFFER_TARGET,
        "active_count": len(active),
        "active": active,
        "accepted": accepted,
        "history": history,
        "delivery_fee": float(order.delivery_fee or 0),
        "auto_dispatch": bool(order.auto_dispatch),
        "partner": {
            "id": partner.id,
            "name": partner.business_name,
            "allow_driver_negotiation": bool(partner.allow_driver_negotiation),
        } if partner else None,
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
