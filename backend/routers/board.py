# /app/backend/routers/board.py
# Delivery Requests — "Later" deliveries (order.is_instant = False). (API path kept as /board.)
#
#   GET  /api/driver/board                     open Later deliveries: "recommended" (same city as the
#                                              driver + a vehicle the sender accepts) and "all" (filterable)
#   POST /api/driver/board/{order_id}/offer    send my price (opening offer). Max BOARD_MAX_OFFERS live
#                                              offers per delivery; then both sides get
#                                              NEGOTIATION_MAX_COUNTERS counter-offers via /negotiate.
#
# Drivers only see what they need to price the job: pickup area (city/state), drop-off city/state,
# items (+ photos, weight), vehicle wanted, date window, budget, payment method. No street address,
# no sender / recipient contact — those come with acceptance (order_live).

from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from config import BOARD_MAX_OFFERS, BOARD_NEGOTIATION_TTL_HOURS
from database import get_db
from dependencies import get_current_user, notify_user
from models import User, Asset, Order, OrderOffer, PriceNegotiation, SavedDriver
from services.commission import check_wallet_for_job
from services.driver_location import payout_for
from services.geo_city import normalize_city
from services.job_claim import ACTIVE_NEGOTIATION_STATUSES
from services.money import money
from services.negotiation import serialize as serialize_neg, MIN_PRICE
from services.vehicle_class import compatible_types_for, order_vehicle_types
from services.rate_limit import rate_limit
from services.job_view import pre_accept_locations, safe_items, closes_at

router = APIRouter(tags=["Delivery Requests"])

OPEN_STATUSES = ("pending", "dispatched")


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _require_driver(user: User) -> None:
    if user.active_role != "driver":
        raise HTTPException(status_code=403, detail="Only drivers can view Delivery Requests")


async def _driver_vehicle_types(db: AsyncSession, user: User) -> set[str]:
    types = set((await db.execute(
        select(Asset.asset_type).where(and_(Asset.owner_id == user.id, Asset.status == "available"))
    )).scalars().all())
    if user.vehicle_type:
        types.add(user.vehicle_type)
    return {t for t in types if t}


def _visible_to(order: Order, driver_id: str) -> bool:
    audience = order.delivery_audience or "general"
    if audience == "my_drivers":
        return driver_id in (order.target_driver_ids or [])
    return True


def _city_match(driver_city: str | None, city: str | None) -> bool:
    key = normalize_city(city)
    return bool(driver_city and key and (driver_city == key or driver_city in key or key in driver_city))


def _card(o: Order, *, driver_types: set[str], driver_city: str | None, live: int,
          my_offer: OrderOffer | None, my_neg: PriceNegotiation | None, saved_customer: bool) -> dict:
    wanted = set(compatible_types_for(order_vehicle_types(o)) or [])
    vehicle_ok = not wanted or bool(wanted & set(compatible_types_for(list(driver_types)) or []))
    # Recommended: the driver is currently in the pickup city or the destination city
    near = "pickup" if _city_match(driver_city, o.pickup_city) else (
        "destination" if _city_match(driver_city, o.delivery_city) else None)
    pickup, drop = pre_accept_locations(o)
    fee = float(o.delivery_fee or o.total_price or 0)
    return {
        "id": o.id,
        "tracking_code": o.tracking_code,
        "pickup_area": pickup["area"] or "Pickup",
        "pickup_city": o.pickup_city,
        "pickup_state": o.pickup_state,
        "pickup_landmark": pickup["landmark"],
        "delivery_area": drop["area"] or "Drop-off",
        "delivery_city": o.delivery_city,
        "delivery_state": o.delivery_state,
        "delivery_landmark": drop["landmark"],
        "items": safe_items(o.items),
        "vehicle_types": order_vehicle_types(o) or [],
        "vehicle_size": o.vehicle_size,
        "preferred_date": o.preferred_date,
        "date_window_end": o.date_window_end,
        "closes_at": closes_at(o),
        "posted_at": o.created_at.isoformat() if o.created_at else None,
        "budget": fee,
        **payout_for(fee),
        "payment_method": o.payment_method,
        "notes": o.notes,
        "offers_count": live,
        "max_offers": BOARD_MAX_OFFERS,
        "vehicle_match": vehicle_ok,
        "recommended": bool(near and vehicle_ok),
        "recommended_reason": (f"You're in the {near} city" if near else None),
        "from_saved_customer": saved_customer,
        "my_offer": {"id": my_offer.id, "status": my_offer.status} if my_offer else None,
        "negotiation": serialize_neg(my_neg, "driver") if my_neg else None,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


@router.get("/api/driver/board", dependencies=[Depends(rate_limit("board_list", 60, 60))])
async def delivery_board(
    pickup_city: Optional[str] = Query(None, max_length=100),
    pickup_state: Optional[str] = Query(None, max_length=100),
    delivery_state: Optional[str] = Query(None, max_length=100),
    vehicle_type: Optional[str] = Query(None, max_length=50),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _require_driver(user)
    q = select(Order).where(and_(
        Order.order_type == "delivery",
        Order.is_instant == False,  # noqa: E712
        Order.status.in_(OPEN_STATUSES),
        Order.job_accepted_at.is_(None),
        Order.return_trip_id.is_(None),
    ))
    if pickup_state:
        q = q.where(func.lower(Order.pickup_state) == pickup_state.strip().lower())
    if delivery_state:
        q = q.where(func.lower(Order.delivery_state) == delivery_state.strip().lower())
    if pickup_city:
        q = q.where(func.lower(Order.pickup_city).contains(pickup_city.strip().lower()))
    orders = (await db.execute(q.order_by(Order.created_at.desc()).limit(200))).scalars().all()

    today = _today()
    filter_types = set(compatible_types_for([vehicle_type]) or []) if vehicle_type else None
    orders = [o for o in orders
              if _visible_to(o, user.id)
              and (o.date_window_end or o.preferred_date or today) >= today      # window not over
              and (not filter_types or not order_vehicle_types(o)
                   or filter_types & set(compatible_types_for(order_vehicle_types(o)) or []))]

    ids = [o.id for o in orders]
    offers, negs, saved_senders = {}, {}, set()
    if ids:
        for off in (await db.execute(select(OrderOffer).where(OrderOffer.order_id.in_(ids)))).scalars().all():
            offers.setdefault(off.order_id, []).append(off)
        negs = {n.order_id: n for n in (await db.execute(select(PriceNegotiation).where(and_(
            PriceNegotiation.order_id.in_(ids), PriceNegotiation.driver_id == user.id,
            PriceNegotiation.status.in_(ACTIVE_NEGOTIATION_STATUSES))))).scalars().all()}
        saved_senders = set((await db.execute(
            select(SavedDriver.sender_id).where(SavedDriver.driver_id == user.id))).scalars().all())

    driver_types = await _driver_vehicle_types(db, user)
    driver_city = user.current_city_key or normalize_city(user.current_city)
    cards = []
    for o in orders:
        mine = next((x for x in offers.get(o.id, []) if x.driver_id == user.id), None)
        if mine and mine.status not in ("offered",):
            continue                          # I declined / was removed — don't show it again
        live = sum(1 for x in offers.get(o.id, []) if x.status == "offered")
        if live >= BOARD_MAX_OFFERS and not mine:
            continue                          # full: 5 drivers already offered
        cards.append(_card(o, driver_types=driver_types, driver_city=driver_city, live=live,
                           my_offer=mine, my_neg=negs.get(o.id), saved_customer=o.merchant_id in saved_senders))
    return {
        "recommended": [c for c in cards if c["recommended"]],
        "all": cards,
        "driver_city": user.current_city,
        "driver_vehicle_types": sorted(driver_types),
        "can_offer": user.verification_status == "verified" and bool(user.driver_onboarding_complete),
    }


class BoardOffer(BaseModel):
    price: Optional[float] = Field(None, gt=0)
    upfront_percent: Optional[int] = Field(None, ge=0, le=100)   # % paid before pickup (0 = none)


@router.post("/api/driver/board/{order_id}/offer", dependencies=[Depends(rate_limit("board_offer", 10, 60))])
async def offer_on_board(order_id: str, body: BoardOffer, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    """Send my price for a Later delivery. The sender can accept, counter or decline."""
    _require_driver(user)
    if user.verification_status != "verified" or not user.driver_onboarding_complete:
        raise HTTPException(status_code=403, detail="Finish your verification and vehicle setup to send offers")

    order = await db.get(Order, order_id)
    if not order or order.order_type != "delivery" or order.is_instant is not False or not _visible_to(order, user.id):
        raise HTTPException(status_code=404, detail="This delivery request is no longer available")
    if order.job_accepted_at or order.status not in OPEN_STATUSES:
        raise HTTPException(status_code=409, detail="This delivery is no longer open")
    if order.merchant_id == user.id:
        raise HTTPException(status_code=400, detail="You can't offer on your own delivery")

    wanted = compatible_types_for(order_vehicle_types(order))
    asset_q = select(Asset).where(and_(Asset.owner_id == user.id, Asset.status == "available"))
    if wanted:
        asset_q = asset_q.where(Asset.asset_type.in_(wanted))
    asset = (await db.execute(asset_q.limit(1))).scalars().first()
    if not asset:
        raise HTTPException(status_code=403, detail="The sender asked for a different vehicle type")

    price = money(body.price or order.delivery_fee or order.total_price or 0)
    from services import upfront as upfront_rules
    upfront = upfront_rules.normalize(body.upfront_percent)
    if price < MIN_PRICE:
        raise HTTPException(status_code=400, detail=f"Minimum delivery price is ₦{MIN_PRICE:,.0f}")
    wallet = await check_wallet_for_job(user, float(price), db)
    if not wallet.get("allowed"):
        raise HTTPException(status_code=402, detail={
            "message": wallet.get("message", "Top up your wallet to cover strapQ's 2% commission"),
            "commission": wallet.get("commission", 0), "dva_details": wallet.get("dva_details")})

    existing = (await db.execute(select(OrderOffer).where(and_(
        OrderOffer.order_id == order_id, OrderOffer.driver_id == user.id)))).scalar_one_or_none()
    if existing and existing.status != "offered":
        raise HTTPException(status_code=409, detail="You can't offer on this delivery again")
    if existing and (await db.execute(select(PriceNegotiation.id).where(and_(
            PriceNegotiation.order_id == order_id, PriceNegotiation.driver_id == user.id,
            PriceNegotiation.status.in_(ACTIVE_NEGOTIATION_STATUSES))))).first():
        raise HTTPException(status_code=409, detail="You already sent an offer — use counter-offer to change it")

    live = (await db.execute(select(func.count()).select_from(OrderOffer).where(and_(
        OrderOffer.order_id == order_id, OrderOffer.status == "offered")))).scalar() or 0
    if not existing and live >= BOARD_MAX_OFFERS:
        raise HTTPException(status_code=409, detail=f"This delivery already has {BOARD_MAX_OFFERS} driver offers")

    now = datetime.now(timezone.utc)
    is_new = existing is None
    if is_new:
        existing = OrderOffer(order_id=order_id, driver_id=user.id, asset_id=asset.id, status="offered",
                              rank=live + 1, score=1.0, offered_at=now)
        db.add(existing)
    neg = PriceNegotiation(
        order_id=order_id, driver_id=user.id,
        merchant_price=order.delivery_fee or order.total_price or price,
        driver_price=price, latest_price=price, latest_by="driver", status="driver_countered",
        round_count=1, merchant_counters=0, driver_counters=0,
        expires_at=now + timedelta(hours=BOARD_NEGOTIATION_TTL_HOURS),
        upfront_percent=upfront,
    )
    db.add(neg)
    order.status = "dispatched"
    order.job_offered_at = order.job_offered_at or now
    await db.commit()

    await notify_user(order.merchant_id, "💼 New offer on your delivery",
                      f"{(user.full_name or 'A driver').split()[0]} offered ₦{price:,.0f}"
                      f"{' with ' + upfront_rules.label(price, upfront) if upfront else ''} for {order.tracking_code}.",
                      f"/orders/{order.id}", db)
    return {"offer_id": existing.id, "negotiation_id": neg.id, "price": float(price),
            "offers_count": live + (1 if is_new else 0),
            "max_offers": BOARD_MAX_OFFERS, "negotiation": serialize_neg(neg, "driver")}
