# /app/backend/services/shipment_service.py
# One way to create an order ("shipment"), whatever the entry point:
#
#   web wizard        POST /api/orders, POST /api/orders/auto-dispatch
#   bulk dispatch     POST /api/orders/bulk
#   public API        POST /v1/shipments
#   deprecated        POST /api/ecommerce/orders, POST /api/external/order
#
# Every entry point is a thin wrapper around create_shipment(), so pricing,
# coordinates, vehicle requirements, recipient linking, launch-phase feature
# flags and driver dispatch behave identically everywhere.

from __future__ import annotations

import logging
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Order, LogisticsPartner, Store
from dependencies import calculate_distance, generate_tracking_code, notify_user, ensure_feature
from services.coverage import coverage_check, static_price
from services.vehicle_class import VEHICLE_TYPES, order_vehicle_types  # noqa: F401 (re-exported)

logger = logging.getLogger("strapq")

MIN_DELIVERY_FEE = 500.0
DEFAULT_DELIVERY_FEE = 1000.0
DELIVERY_TYPES = ("delivery", "logistics")

# Geocoders return the country centroid when they only understood "Nigeria".
# An order pinned there would be matched against drivers hundreds of km away.
_NIGERIA_CENTROID = (9.0820, 8.6753)


def is_placeholder_coord(lat: Optional[float], lng: Optional[float]) -> bool:
    return (lat is not None and lng is not None
            and abs(lat - _NIGERIA_CENTROID[0]) < 1e-3 and abs(lng - _NIGERIA_CENTROID[1]) < 1e-3)


# ── recipients ──────────────────────────────────────────────────────────────

def _phone_key(phone: str) -> str:
    """Last 10 digits, so 0803…, 234803… and +234 803… compare equal."""
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else ""


async def _account_by_phone(db: AsyncSession, phone: str) -> Optional[str]:
    key = _phone_key(phone)
    if not key:
        return None
    digits_only = User.phone
    for ch in (" ", "-", "+", "(", ")", "."):
        digits_only = func.replace(digits_only, ch, "")
    rows = (await db.execute(select(User.id, User.phone).where(digits_only.like(f"%{key}")))).all()
    matches = [uid for uid, p in rows if _phone_key(p) == key]
    return matches[0] if len(matches) == 1 else None   # ambiguous → don't guess


def ensure_recipient(order_data, order_type: str, source: str) -> None:
    """Web orders must say who receives the goods: recipient details, or 'I'm the recipient'.
    (API / bulk integrations keep the old default: no recipient = the sender receives it.)"""
    if source != "web" or order_type not in DELIVERY_TYPES:
        return
    if getattr(order_data, "recipient_is_sender", None):
        return
    if not (getattr(order_data, "recipient_phone", None) or getattr(order_data, "recipient_email", None)):
        raise HTTPException(status_code=422, detail={
            "code": "recipient_required",
            "message": "Add the recipient's phone number, or tick \"I'm receiving it myself\".",
        })


async def apply_recipient(order: Order, order_data, db: AsyncSession, sender: Optional[User] = None) -> None:
    """Copy recipient details; link a strapQ account when the email (or phone) matches one.

    recipient_is_sender=True: the sender receives the goods themselves — their own name/phone are
    shown to the driver and the delivery code goes to their account (no extra recipient code)."""
    if getattr(order_data, "recipient_is_sender", None) and sender is not None:
        order.off_platform_recipient_name = sender.full_name
        order.off_platform_recipient_phone = sender.phone
        order.recipient_email = None
        order.recipient_user_id = None
        order.recipient_is_sender = True
        return
    if order_data.recipient_name:
        order.off_platform_recipient_name = order_data.recipient_name
    if order_data.recipient_phone:
        order.off_platform_recipient_phone = order_data.recipient_phone
    if order_data.recipient_email:
        email = str(order_data.recipient_email).strip().lower()
        order.recipient_email = email
        account = (await db.execute(select(User.id).where(func.lower(User.email) == email).limit(1))).scalars().first()
        if account and account != order.merchant_id:
            order.recipient_user_id = account
    if not order.recipient_user_id and order_data.recipient_phone:
        account = await _account_by_phone(db, order_data.recipient_phone)
        if account and account != order.merchant_id:
            order.recipient_user_id = account


async def notify_recipient(order: Order, sender: User, db: AsyncSession) -> None:
    """Heads-up to an on-platform recipient. The code itself is only shown in-app once a driver is assigned."""
    if not order.recipient_user_id:
        return
    who = sender.business_name or sender.full_name or "Someone"
    try:
        await notify_user(order.recipient_user_id, "A delivery is coming your way",
                          f"{who} is sending you a package ({order.tracking_code}). "
                          f"Your delivery code will appear on your dashboard once a driver is assigned.",
                          "/dashboard", db)
    except Exception as e:  # best-effort
        logger.warning(f"recipient notify failed: {e}")


# ── pricing ─────────────────────────────────────────────────────────────────

async def calculate_delivery_price(order_data, db: AsyncSession) -> tuple[float, Optional[str], Optional[LogisticsPartner]]:
    """
    Calculate delivery price and determine partner.
    Supports:
    1. 'logistics_company': calculated via LogisticsPartner rate card (base_drop_fee + km * price_per_km, or static zonal rate)
    2. 'name_price': merchant sets offered_price (min ₦500)
    """
    partner = None
    partner_id = order_data.logistics_partner_id

    if partner_id:
        result = await db.execute(
            select(LogisticsPartner).where(LogisticsPartner.id == partner_id, LogisticsPartner.is_active == True)  # noqa: E712
        )
        partner = result.scalar_one_or_none()

    if partner:
        pick = order_data.pickup_location
        drop = order_data.delivery_location
        route = dict(
            pickup_city=pick.city if pick else None, pickup_state=pick.state if pick else None,
            delivery_city=drop.city if drop else None, delivery_state=drop.state if drop else None,
        )
        # The carrier must serve both ends (by state, or a specific city route)
        ok, reason = coverage_check(partner, strict=False, **route)
        if not ok:
            raise HTTPException(status_code=400, detail=reason)

        # Distance calculation
        dist_km = 10.0  # default estimate
        if pick and drop and None not in (pick.lat, pick.lng, drop.lat, drop.lng):
            dist_km = max(1.0, calculate_distance(pick.lat, pick.lng, drop.lat, drop.lng))

        if partner.pricing_model == "static":
            price = static_price(partner, **route)
        else:
            # A configured base fee of 0 is a real 0, not "unset"
            base = float(partner.base_drop_fee) if partner.base_drop_fee is not None else 1000.0
            rate_km = float(partner.price_per_km) if partner.price_per_km is not None else 100.0
            price = base + (rate_km * dist_km)
            if order_data.slots_needed and partner.price_per_slot:
                price += float(partner.price_per_slot) * order_data.slots_needed

        return max(MIN_DELIVERY_FEE, round(float(price), 2)), partner.id, partner

    # Mode: Name your price / offered_price (min ₦500)
    for value in (order_data.offered_price, order_data.delivery_fee, order_data.total_price):
        if value and float(value) > 0:
            return max(MIN_DELIVERY_FEE, round(float(value), 2)), None, None

    return DEFAULT_DELIVERY_FEE, None, None


# ── locations ───────────────────────────────────────────────────────────────

async def _geocode(loc) -> None:
    """Fill lat/lng from the address when the client didn't send coordinates."""
    if loc is None or (loc.lat is not None and loc.lng is not None):
        return
    if not (loc.address or loc.city):
        return
    from routers.geocoding import geocode_address
    found = await geocode_address(loc.address or "", loc.city or "", loc.state or "")
    if found and not is_placeholder_coord(found["lat"], found["lng"]):
        loc.lat, loc.lng = found["lat"], found["lng"]


def _apply_store_pickup(order_data, store: Store) -> None:
    """A store supplies the pickup point (fields the caller sent still win)."""
    from schemas import LocationModel
    loc = order_data.pickup_location or LocationModel()
    loc.address = loc.address or store.pickup_address
    loc.city = loc.city or store.pickup_city
    loc.state = loc.state or store.pickup_state
    if loc.lat is None or loc.lng is None:
        loc.lat, loc.lng = store.pickup_lat, store.pickup_lng
    order_data.pickup_location = loc


async def resolve_delivery_locations(order_data) -> None:
    """Geocode missing coordinates and reject unusable ones (raises 422)."""
    for label, loc in (("pickup", order_data.pickup_location), ("delivery", order_data.delivery_location)):
        if loc is None:
            raise HTTPException(status_code=422, detail=f"{label}_location is required for a delivery")
        await _geocode(loc)
        if loc.lat is None or loc.lng is None:
            raise HTTPException(
                status_code=422,
                detail=f"Could not locate the {label} address. Pick it on the map or add the street, area and city.",
            )
        if is_placeholder_coord(loc.lat, loc.lng):
            raise HTTPException(
                status_code=422,
                detail=f"The {label} location is too vague (it points at the middle of Nigeria). Add the street and city.",
            )


# How the sender pays the driver (off-platform, agreed price): cash on pickup/delivery or bank transfer
PAYMENT_METHODS = ("cash", "transfer")


def _landmark(loc) -> Optional[str]:
    """The landmark the sender typed (or the one embedded as "… (Landmark: X)" in the address)."""
    if loc is None:
        return None
    lm = (getattr(loc, "landmark", None) or "").strip()
    if not lm and loc.address:
        import re as _re
        m = _re.search(r"\(Landmark:\s*([^)]+)\)", loc.address) or _re.match(r"^Near\s+(.+)$", loc.address.strip())
        lm = m.group(1).strip() if m else ""
    return lm[:255] or None


def normalize_payment_method(method: Optional[str]) -> str:
    m = (method or "transfer").strip().lower()
    if m in ("bank_transfer", "bank", "online"):
        m = "transfer"
    if m not in PAYMENT_METHODS:
        raise HTTPException(status_code=422, detail="payment_method must be 'cash' or 'transfer'")
    return m


def normalize_vehicle_type(vehicle_type: Optional[str]) -> Optional[str]:
    vtype = (vehicle_type or "").strip().lower() or None
    if vtype == "keke":
        vtype = "tricycle"
    if vtype == "okada":
        vtype = "motorcycle"
    if vtype and vtype not in VEHICLE_TYPES:
        raise HTTPException(status_code=422, detail=f"Unknown vehicle_type '{vehicle_type}'. Use one of: {', '.join(VEHICLE_TYPES)}")
    return vtype


def normalize_vehicle_types(vehicle_type: Optional[str] = None, vehicle_types=None) -> Optional[list[str]]:
    """Single + multi-select vehicle request → ordered, de-duplicated list (None = any vehicle).
    keke → tricycle, okada → motorcycle; unknown types are rejected with 422."""
    raw = []
    if vehicle_type:
        raw.append(vehicle_type)
    if isinstance(vehicle_types, str):
        vehicle_types = [p for p in vehicle_types.replace(";", ",").split(",")]
    raw.extend(vehicle_types or [])
    out: list[str] = []
    for v in raw:
        n = normalize_vehicle_type(v)
        if n and n not in out:
            out.append(n)
    return out or None


async def get_store(db: AsyncSession, account_id: str, store_id: Optional[str] = None,
                    external_id: Optional[str] = None) -> Optional[Store]:
    """A store owned by account_id, by strapQ id or the merchant's own external id (404 if given but missing)."""
    if not store_id and not external_id:
        return None
    q = select(Store).where(Store.account_id == account_id)
    q = q.where(Store.id == store_id) if store_id else q.where(Store.external_id == external_id)
    store = (await db.execute(q)).scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=404, detail=f"Store not found: {store_id or external_id}")
    if store.status != "active":
        raise HTTPException(status_code=409, detail=f"Store {store.name} is inactive")
    return store


# ── verification ────────────────────────────────────────────────────────────

def ensure_sender_verified(user: User, source: str = "web") -> None:
    """Businesses must be KYC-verified to send deliveries; individuals (basic) are exempt.
    API / bulk / e-commerce sources are business features, so they always need it."""
    from config import REQUIRE_BUSINESS_VERIFICATION
    if not REQUIRE_BUSINESS_VERIFICATION:
        return
    is_business = user.active_role == "merchant" or source in ("api", "bulk", "legacy_ecommerce", "legacy_external")
    if is_business and user.verification_status != "verified":
        pending = user.verification_status == "under_review"
        raise HTTPException(status_code=403, detail={
            "code": "verification_required",
            "verification_status": user.verification_status,
            "message": ("Your business verification is being reviewed — you can send deliveries once it's approved."
                        if pending else
                        "Verify your business (director's NIN) to start sending deliveries."),
        })


# ── create ──────────────────────────────────────────────────────────────────

async def create_shipment(
    db: AsyncSession,
    user: User,
    order_data,
    *,
    source: str = "web",
    dispatch: bool = False,
    store: Optional[Store] = None,
    external_order_id: Optional[str] = None,
    meta: Optional[dict] = None,
    status: Optional[str] = None,
) -> tuple[Order, Optional[dict]]:
    """
    Validate, price, persist and (optionally) dispatch one order.

    `order_data` is a schemas.OrderCreate (or compatible object).
    dispatch=True offers it to the top drivers right away (services.matching.fill_offers)
    and, unless the caller set auto_dispatch=False, keeps re-offering it in the dispatch
    cycle until a driver accepts.

    Returns (order, dispatch_result | None).
    """
    from services.matching import fill_offers   # local import: matching imports dependencies too

    ensure_sender_verified(user, source)
    order_type = (order_data.order_type or "delivery").lower()
    ensure_recipient(order_data, order_type, source)
    if order_type == "storage" or order_data.slots_needed and order_type != "delivery":
        ensure_feature("storage")
    if order_data.logistics_partner_id or (order_data.pricing_mode or "") == "logistics_company":
        ensure_feature("providers")

    if store is not None:
        _apply_store_pickup(order_data, store)

    vehicle_types = normalize_vehicle_types(getattr(order_data, "vehicle_type", None),
                                            getattr(order_data, "vehicle_types", None))
    vehicle_type = vehicle_types[0] if vehicle_types else None

    total_price = 0.0
    delivery_fee = 0.0
    assigned_partner_id = None
    if order_type == "storage" and order_data.slots_needed:
        # Default rate: 500 per slot per day
        total_price = order_data.slots_needed * 500 * (order_data.storage_duration_days or 1)
    elif order_type in DELIVERY_TYPES:
        await resolve_delivery_locations(order_data)
        delivery_fee, assigned_partner_id, _ = await calculate_delivery_price(order_data, db)
        total_price = delivery_fee

    pick, drop = order_data.pickup_location, order_data.delivery_location
    is_later = order_data.is_instant is False and order_type in DELIVERY_TYPES
    audience = (getattr(order_data, "delivery_audience", None) or "general").lower()
    targets = list(dict.fromkeys(getattr(order_data, "target_driver_ids", None) or [])) or None
    if audience in ("my_drivers", "both") and not targets:
        raise HTTPException(status_code=422, detail="Pick at least one driver from My Drivers, or send to all drivers.")
    if is_later and not order_data.preferred_date:
        raise HTTPException(status_code=422, detail="Choose the date (or date window) for this delivery.")
    # 'Later' deliveries sit on the board — no automatic proximity re-dispatch
    auto = False if is_later else (order_data.auto_dispatch if order_data.auto_dispatch is not None else bool(dispatch))

    order = Order(
        merchant_id=user.id,
        order_type=order_type,
        tracking_code=generate_tracking_code(),
        items=[item.model_dump() if hasattr(item, "model_dump") else dict(item) for item in (order_data.items or [])],
        pickup_address=pick.address if pick else None,
        pickup_city=pick.city if pick else None,
        pickup_state=pick.state if pick else None,
        pickup_lat=pick.lat if pick else None,
        pickup_lng=pick.lng if pick else None,
        pickup_landmark=_landmark(pick),
        delivery_address=drop.address if drop else None,
        delivery_city=drop.city if drop else None,
        delivery_state=drop.state if drop else None,
        delivery_lat=drop.lat if drop else None,
        delivery_lng=drop.lng if drop else None,
        delivery_landmark=_landmark(drop),
        storage_duration_days=order_data.storage_duration_days,
        slots_booked=order_data.slots_needed,
        delivery_fee=delivery_fee,
        total_price=total_price,
        assigned_partner_id=assigned_partner_id,
        notes=order_data.notes,
        preferred_date=order_data.preferred_date,
        date_window_end=getattr(order_data, "date_window_end", None) if is_later else None,
        delivery_audience=audience,
        target_driver_ids=targets if audience != "general" else None,
        return_trip_id=getattr(order_data, "return_trip_id", None),
        is_instant=order_data.is_instant if order_data.is_instant is not None else True,
        payment_bearer=order_data.payment_bearer or "sender",
        payment_method=normalize_payment_method(getattr(order_data, "payment_method", None)),
        auto_dispatch=bool(auto),
        vehicle_type=vehicle_type,
        vehicle_types=vehicle_types,
        vehicle_size=getattr(order_data, "vehicle_size", None),
        min_seats=getattr(order_data, "min_seats", None),
        source=source,
        store_id=store.id if store else None,
        external_order_id=external_order_id,
        meta=meta or None,
    )
    if status:
        order.status = status
    await apply_recipient(order, order_data, db, sender=user)

    db.add(order)
    await db.commit()
    await db.refresh(order)
    await notify_recipient(order, user, db)

    result = None
    if order_type in DELIVERY_TYPES and (dispatch or (is_later and order.target_driver_ids)):
        # Instant: nearby drivers (+ chosen saved drivers). Later: only the chosen saved drivers get
        # a direct offer; everyone else finds it on the delivery board.
        result = await fill_offers(order, db, exclude_driver_ids=order_data.exclude_driver_ids or [])
    return order, result
