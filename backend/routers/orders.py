# /app/backend/routers/orders.py
# Order endpoints — CRUD, matching, auto-dispatch, assignment, tracking.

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
    DriverTrip,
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
    find_eligible_drivers, fill_offers, serialize_order_offers,
    public_driver_view, OFFER_TARGET,
)
from services.geo_city import match_city_keys
from services.coverage import coverage_check, static_price
from services import order_state
from config import REQUIRE_DELIVERY_CODE
from services.delivery_completion import (
    complete_delivery, run_delivery_side_effects, lock_order, append_timeline,
)
from models import OrderOffer
from services.job_claim import close_negotiations
# Order creation lives in one service shared by web, bulk, /v1 and legacy endpoints.
# Re-exported here for existing callers/tests.
from services.shipment_service import (
    create_shipment, calculate_delivery_price,
    apply_recipient as _apply_recipient, notify_recipient as _notify_recipient,
    _phone_key, _account_by_phone,
    _geocode as geocode_location, is_placeholder_coord, normalize_vehicle_type,
)
from services.vehicle_class import compatible_types
from services.driver_location import tracking_poll_seconds
from services.commission import required_wallet_balance
from dependencies import ensure_feature
from dependencies import Actor, as_actor, require_permission, resolve_actor
from services.rate_limit import rate_limit


from pydantic import BaseModel

router = APIRouter(tags=['Orders'])

from routers.handover import handover_summary


# ==================== ORDER ENDPOINTS ====================

@router.get("/api/orders")
async def get_orders(
    actor: Actor = Depends(require_permission("orders:view")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner  # team members see the business's orders
    result = await db.execute(
        select(Order).where(Order.merchant_id == user.id).order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    # Driver names + whether each driver is already in the sender's "My Drivers"
    driver_ids = {o.assigned_driver_id for o in orders if o.assigned_driver_id}
    names, saved_ids = {}, set()
    if driver_ids:
        from models import SavedDriver
        names = dict((await db.execute(select(User.id, User.full_name).where(User.id.in_(driver_ids)))).all())
        saved_ids = set((await db.execute(select(SavedDriver.driver_id).where(and_(
            SavedDriver.sender_id == user.id, SavedDriver.driver_id.in_(driver_ids))))).scalars().all())
    # Live driver offers on orders still waiting for a driver (e.g. "3 offers" on a Later delivery)
    waiting = [o.id for o in orders if o.status in ("pending", "dispatched") and not o.assigned_driver_id]
    offer_counts = {}
    if waiting:
        offer_counts = dict((await db.execute(
            select(OrderOffer.order_id, func.count()).where(and_(
                OrderOffer.order_id.in_(waiting), OrderOffer.status == "offered"))
            .group_by(OrderOffer.order_id))).all())
    
    return [{
        "id": o.id,
        "merchant_id": o.merchant_id,
        "order_type": o.order_type,
        "status": o.status,
        "tracking_code": o.tracking_code,
        "items": o.items or [],
        "pickup_location": {
            "address": o.pickup_address,
            "city": o.pickup_city,
            "state": o.pickup_state,
            "lat": o.pickup_lat,
            "lng": o.pickup_lng
        } if o.pickup_city else None,
        "delivery_location": {
            "address": o.delivery_address,
            "city": o.delivery_city,
            "state": o.delivery_state,
            "lat": o.delivery_lat,
            "lng": o.delivery_lng
        } if o.delivery_city else None,
        "storage_duration_days": o.storage_duration_days,
        "slots_booked": o.slots_booked,
        "total_price": o.total_price,
        "delivery_fee": o.delivery_fee,
        "assigned_assets": o.assigned_assets or [],
        "driver_rating": o.driver_rating,
        "driver_review": o.driver_review,
        "notes": o.notes,
        "preferred_date": o.preferred_date,
        "date_window_end": o.date_window_end,
        "is_instant": o.is_instant is not False,
        "delivery_audience": o.delivery_audience or "general",
        "return_trip_id": o.return_trip_id,
        "assigned_driver_name": names.get(o.assigned_driver_id),
        "driver_is_saved": o.assigned_driver_id in saved_ids,
        "offers_count": offer_counts.get(o.id, 0),
        "paid": o.paid,
        "payment_method": o.payment_method,
        "vehicle_types": o.vehicle_types or ([o.vehicle_type] if o.vehicle_type else []),
        "assigned_driver_id": o.assigned_driver_id,
        "recipient_name": o.off_platform_recipient_name,
        "recipient_phone": o.off_platform_recipient_phone,
        "recipient_email": o.recipient_email,
        "handover": handover_summary(o),
        "created_at": o.created_at.isoformat() if o.created_at else None
    } for o in orders]


@router.post("/api/orders", dependencies=[Depends(rate_limit("order_create", 20, 60))])
async def create_order(
    order_data: OrderCreate,
    actor: Actor = Depends(require_permission("orders:create")),
    db: AsyncSession = Depends(get_db)
):
    """Create an order. Delivery orders need geocodable pickup/drop locations.
    Set auto_dispatch=true to start offering it to drivers immediately."""
    actor = as_actor(actor)
    dispatch = bool(order_data.auto_dispatch)
    order, result = await create_shipment(db, actor.owner, order_data, source="web", dispatch=dispatch,
                                          meta=actor.audit_meta())
    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "total_price": order.total_price,
        "delivery_fee": order.delivery_fee,
        "dispatched_to": len(result["new"]) if result else 0,
        "message": "Order created successfully"
    }

@router.post("/api/orders/match", dependencies=[Depends(rate_limit("driver_search", 20, 60))])
async def match_order(
    order_data: OrderCreate,
    actor: Actor = Depends(require_permission("orders:create")),
    db: AsyncSession = Depends(get_db)
):
    """
    Find matching assets/drivers for an order using intelligent scoring.

    For delivery orders: uses proximity-based driver matching with scoring
    (proximity 40%, rating 25%, trust tier 20%, completion rate 15%).
    Expanding radius around the pickup: 100 m → 500 m → 1 km → 5 km (nearest ring first).
    `vehicle_types` is a multi-select: riders with ANY of the chosen vehicles qualify.

    For storage orders: uses existing asset-based matching (4-quadrant filter).
    """

    if order_data.logistics_partner_id or (order_data.pricing_mode or "") == "logistics_company":
        ensure_feature("providers")
    from services.shipment_service import ensure_sender_verified
    ensure_sender_verified(as_actor(actor).owner)

    # ── DELIVERY ORDERS: top-3 drivers in the pickup city ──
    if order_data.order_type in ("delivery", "logistics"):
        await geocode_location(order_data.pickup_location)
        pickup_lat = order_data.pickup_location.lat if order_data.pickup_location else None
        pickup_lng = order_data.pickup_location.lng if order_data.pickup_location else None

        if pickup_lat is None or pickup_lng is None or is_placeholder_coord(pickup_lat, pickup_lng):
            raise HTTPException(
                status_code=422,
                detail="Could not locate the pickup address. Pick it on the map or add the street, area and city."
            )

        typed_city = order_data.pickup_location.city if order_data.pickup_location else None
        city_keys, city = await match_city_keys(pickup_lat, pickup_lng, typed_city)

        delivery_fee, partner_id, partner = await calculate_delivery_price(order_data, db)

        from services.matching import search_drivers, saved_driver_candidates
        from services.shipment_service import normalize_vehicle_types
        from services.vehicle_class import compatible_types_for
        wanted = normalize_vehicle_types(order_data.vehicle_type, order_data.vehicle_types)
        min_wallet = required_wallet_balance(delivery_fee) if delivery_fee and float(delivery_fee) > 0 else None
        audience = (order_data.delivery_audience or "general").lower()

        # The sender's chosen saved drivers ("My Drivers") come first, wherever they are
        saved = []
        if audience in ("my_drivers", "both") and order_data.target_driver_ids:
            order_data.vehicle_types = wanted
            saved = await saved_driver_candidates(order_data, db, sender_id=as_actor(actor).owner.id,
                                                  exclude=set(order_data.exclude_driver_ids or []),
                                                  min_wallet_balance=min_wallet)
        if audience == "my_drivers":
            search = {"drivers": [], "radius_km": None, "searched_km": [], "rings_km": [order_data.max_radius_km or 50.0]}
        else:
            search = await search_drivers(
                pickup_lat=pickup_lat,
                pickup_lng=pickup_lng,
                order_type=order_data.order_type,
                is_instant=order_data.is_instant if order_data.is_instant is not None else True,
                # First pass may be capped (e.g. 0.5 km); the sender can then widen to 50 km
                max_radius_km=order_data.max_radius_km,
                exclude_driver_ids=list(set(order_data.exclude_driver_ids or []) | {d["driver_id"] for d in saved}),
                limit=OFFER_TARGET,
                db=db,
                # Logistics company chosen: only its own drivers
                company_user_id=partner.user_id if partner else None,
                vehicle_types=compatible_types_for(wanted),
                min_vehicle_size=order_data.vehicle_size,
                min_seats=order_data.min_seats,
                # Same wallet rule as fill_offers: hide independent drivers who couldn't accept
                min_wallet_balance=min_wallet,
            )
        drivers = saved + search["drivers"]

        return {
            "matches": [public_driver_view(d) for d in drivers],
            "count": len(drivers),
            "target": OFFER_TARGET,
            "city": city,
            "vehicle_types": wanted or [],                 # [] = any vehicle
            "search_radius_km": search["radius_km"],       # ring the drivers were found in (None = nobody)
            "searched_radii_km": search["searched_km"],    # rings tried, smallest first
            "max_radius_km": search["rings_km"][-1],
            "radius_capped": bool(order_data.max_radius_km),   # first pass only (e.g. 500 m) — can be widened
            "match_type": "driver_scored",
            "estimated_delivery_fee": delivery_fee,
            "assigned_partner_id": partner_id,
            "partner_name": partner.business_name if partner else None,
            "partner_allows_negotiation": bool(partner.allow_driver_negotiation) if partner else True,
        }

    # ── STORAGE ORDERS: asset-based matching (existing logic) ──
    ensure_feature("storage")
    query = select(Asset).where(Asset.status == "available")

    if order_data.order_type == "storage":
        query = query.where(Asset.asset_type.in_(["warehouse", "dark_store", "cold_storage"]))

        if order_data.storage_category:
            query = query.where(Asset.storage_category == order_data.storage_category)
        if order_data.perishable_type:
            query = query.where(Asset.perishable_type == order_data.perishable_type)
        if order_data.slots_needed:
            query = query.where(Asset.available_slots >= order_data.slots_needed)
    else:
        from services.vehicle_class import VEHICLE_TYPES as _VEHICLE_TYPES
        query = query.where(Asset.asset_type.in_(_VEHICLE_TYPES))

    if order_data.pickup_location and order_data.pickup_location.city:
        query = query.where(Asset.city == order_data.pickup_location.city)

    result = await db.execute(query.limit(10))
    assets = result.scalars().all()

    matches = []
    for asset in assets:
        match_data = {
            "asset_id": asset.id,
            "name": asset.name,
            "asset_type": asset.asset_type,
            "location": {
                "city": asset.city,
                "state": asset.state,
                "lat": asset.lat,
                "lng": asset.lng
            },
            "is_trusted": asset.is_trusted,
            "available_slots": asset.available_slots,
            "price_per_slot": asset.price_per_slot,
            "price_per_day": asset.price_per_day
        }

        if order_data.order_type == "storage" and order_data.slots_needed:
            price = (asset.price_per_slot or 500) * order_data.slots_needed * (order_data.storage_duration_days or 1)
            match_data["estimated_price"] = price

            if asset.storage_category and asset.perishable_type:
                ref = get_slot_reference(asset.storage_category, asset.perishable_type)
                match_data["slot_reference"] = ref.reference_text

        matches.append(match_data)

    matches.sort(key=lambda x: (-x.get("is_trusted", False), x.get("estimated_price", 0)))

    return {"matches": matches, "count": len(matches), "match_type": "asset_storage"}


@router.post("/api/orders/auto-dispatch", dependencies=[Depends(rate_limit("order_create", 20, 60))])
async def auto_dispatch(
    order_data: OrderCreate,
    actor: Actor = Depends(require_permission("orders:create")),
    db: AsyncSession = Depends(get_db)
):
    """
    One-click: create order + auto-assign to top 3 scored drivers simultaneously.

    First driver to accept wins. Others' offers are cancelled.
    If all reject, auto-reassigns to the next batch.

    Returns the order + list of notified drivers.
    """
    if order_data.auto_dispatch is None:
        # The wizard's one-click dispatch keeps searching unless the merchant opts out
        order_data.auto_dispatch = True
    actor = as_actor(actor)
    order, result = await create_shipment(db, actor.owner, order_data, source="web", dispatch=True,
                                          meta=actor.audit_meta())
    result = result or {"new": [], "city": order.pickup_city}
    drivers = result["new"]

    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "total_price": order.total_price,
        "delivery_fee": order.delivery_fee,
        "city": result["city"],
        "auto_dispatch": bool(order.auto_dispatch),
        "dispatched_to": len(drivers),
        "drivers": [{
            "driver_id": d["driver_id"],
            "full_name": d["full_name"],
            "distance_km": d["distance_km"],
            "eta_minutes": d["eta_minutes"],
            "rating": d["rating"],
            "score": d["score"],
        } for d in drivers],
        "message": f"Order created and offered to {len(drivers)} driver(s) in {result['city'] or 'your area'}" if drivers
                   else "Order created but no drivers are available in this city right now. Use 'Search again' as drivers come online.",
    }


# ==================== DRIVER OFFERS (merchant view) ====================

async def _merchant_order(order_id: str, actor, db: AsyncSession) -> Order:
    """The order, if `actor` (an Actor, or a bare User) acts for its merchant (or is admin)."""
    actor = as_actor(actor)
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.merchant_id != actor.owner.id and "admin" not in (actor.user.roles or []):
        raise HTTPException(status_code=403, detail="Not authorized for this order")
    return order


@router.get("/api/orders/{order_id}/offers")
async def get_order_offers(
    order_id: str,
    actor: Actor = Depends(require_permission("orders:dispatch")),
    db: AsyncSession = Depends(get_db)
):
    """Live driver recommendations (up to 3), the accepted driver, and offer history."""
    order = await _merchant_order(order_id, actor, db)
    return await serialize_order_offers(order, db)


@router.post("/api/orders/{order_id}/offers/{offer_id}/remove")
async def remove_order_offer(
    order_id: str,
    offer_id: str,
    actor: Actor = Depends(require_permission("orders:dispatch")),
    db: AsyncSession = Depends(get_db)
):
    """Merchant rejects a recommended driver. The next-best driver in the city fills the slot."""
    order = await _merchant_order(order_id, actor, db)
    if order.job_accepted_at:
        raise HTTPException(status_code=409, detail="A driver has already accepted this job")

    offer = (await db.execute(
        select(OrderOffer).where(and_(OrderOffer.id == offer_id, OrderOffer.order_id == order_id))
    )).scalar_one_or_none()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    if offer.status != "offered":
        raise HTTPException(status_code=409, detail="This driver is no longer on the offer list")

    offer.status = "removed"
    offer.reason = "removed_by_merchant"
    offer.responded_at = datetime.now(timezone.utc)
    await close_negotiations(db, order_id, driver_id=offer.driver_id, status="declined")
    await db.commit()

    result = await fill_offers(order, db)
    payload = await serialize_order_offers(order, db)
    payload["replacements_offered"] = len(result["new"])
    return payload


@router.post("/api/orders/{order_id}/offers/refill", dependencies=[Depends(rate_limit("driver_search", 20, 60))])
async def refill_order_offers(
    order_id: str,
    actor: Actor = Depends(require_permission("orders:dispatch")),
    db: AsyncSession = Depends(get_db)
):
    """'Search again': top the order back up to 3 live offers (e.g. after drivers come online)."""
    order = await _merchant_order(order_id, actor, db)
    result = await fill_offers(order, db)
    payload = await serialize_order_offers(order, db)
    payload["replacements_offered"] = len(result["new"])
    return payload


@router.put("/api/orders/{order_id}/auto-dispatch")
async def set_order_auto_dispatch(
    order_id: str,
    body: AutoDispatchToggle,
    actor: Actor = Depends(require_permission("orders:dispatch")),
    db: AsyncSession = Depends(get_db)
):
    """Turn automatic driver search on/off for an order still waiting for a driver."""
    order = await _merchant_order(order_id, actor, db)
    if order.job_accepted_at:
        raise HTTPException(status_code=409, detail="A driver has already accepted this job")
    order.auto_dispatch = body.enabled
    await db.commit()
    new = 0
    if body.enabled and order.order_type == "delivery":
        new = len((await fill_offers(order, db))["new"])
    payload = await serialize_order_offers(order, db)
    payload["replacements_offered"] = new
    return payload

class PaymentMethodUpdate(BaseModel):
    payment_method: str


@router.put("/api/orders/{order_id}/payment-method")
async def set_order_payment_method(
    order_id: str,
    body: PaymentMethodUpdate,
    actor: Actor = Depends(require_permission("orders:create")),
    db: AsyncSession = Depends(get_db)
):
    """Sender chooses how the driver is paid — cash or bank transfer — e.g. once a
    negotiated price is agreed. Allowed until the order is delivered. The driver is notified."""
    from services.shipment_service import normalize_payment_method
    order = await _merchant_order(order_id, actor, db)
    if order.status in ("delivered", "completed", "cancelled"):
        raise HTTPException(status_code=409, detail=f"Order is already {order.status}")
    method = normalize_payment_method(body.payment_method)
    changed = method != order.payment_method
    order.payment_method = method
    await db.commit()
    if changed and order.assigned_driver_id:
        label = "cash" if method == "cash" else "bank transfer"
        await notify_user(order.assigned_driver_id, "Payment method updated",
                          f"{order.tracking_code}: the sender will pay by {label}.", "/driver", db)
    return {"id": order.id, "payment_method": order.payment_method}


@router.put("/api/orders/{order_id}/status")
async def update_order_status(
    order_id: str,
    new_status: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    x_act_as: Optional[str] = Header(None, alias="X-Act-As"),
):
    new_status = (new_status or "").strip().lower()
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Who is asking?
    is_admin = "admin" in (user.roles or [])
    is_merchant = order.merchant_id == user.id
    member = None  # team member acting for the order's merchant (X-Act-As)
    if not is_merchant and isinstance(x_act_as, str) and x_act_as and x_act_as == order.merchant_id:
        try:
            member = await resolve_actor(user, x_act_as, db)
        except HTTPException:
            member = None
    is_carrier = order.assigned_driver_id == user.id
    if not is_carrier and order.assigned_assets:
        provider_check = await db.execute(
            select(Asset.id).where(and_(
                Asset.id.in_(order.assigned_assets),
                Asset.owner_id == user.id
            )).limit(1)
        )
        is_carrier = provider_check.scalar_one_or_none() is not None

    member_allowed = set()
    if member is not None:
        if member.can("orders:cancel"):
            member_allowed.add(order_state.CANCELLED)
        if member.can("orders:dispatch"):
            member_allowed.add(order_state.COMPLETED)

    if not (is_admin or is_merchant or is_carrier or member_allowed):
        raise HTTPException(status_code=403, detail="Not authorized")

    # What may each party set? (admin: any legal transition)
    allowed_for_role = set()
    if is_merchant:
        allowed_for_role |= {order_state.CANCELLED, order_state.COMPLETED}
    if is_carrier:
        allowed_for_role |= {order_state.IN_TRANSIT, order_state.DELIVERED}
    allowed_for_role |= member_allowed
    if not is_admin and new_status not in allowed_for_role:
        raise HTTPException(status_code=403, detail=f"You cannot set status '{new_status}' on this order")

    # Strict handover: carriers must use the pickup / delivery-code endpoints
    if REQUIRE_DELIVERY_CODE and is_carrier and not is_admin:
        if new_status == order_state.DELIVERED:
            raise HTTPException(status_code=409, detail="Delivery code required — enter the recipient's code via POST /api/orders/{id}/deliver")
        if new_status == order_state.IN_TRANSIT:
            raise HTTPException(status_code=409, detail="Pickup must be confirmed by the vendor — use POST /api/orders/{id}/pickup")

    # Repeating "delivered" is a harmless no-op (never re-charges commission)
    if new_status == order_state.DELIVERED:
        order, changed = await complete_delivery(
            db, order_id, actor_id=user.id, method="status_update",
        )
        if changed:
            await run_delivery_side_effects(order, db, "✅ Delivery marked complete by the carrier.")
        return {"message": "Status updated" if changed else "Already delivered", "status": order.status}

    order = await lock_order(db, order_id)
    if order.status == new_status:
        return {"message": "Status unchanged", "status": order.status}
    order_state.assert_transition(order.status, new_status)

    order.status = new_status
    append_timeline(order, new_status, user.id)
    if new_status == order_state.CANCELLED:
        if order.commission_deducted and not order.pickup_verified:
            from services.commission import refund_commission
            await refund_commission(order, db, reason="order cancelled before pickup")
        # Withdraw any live driver offers
        await db.execute(
            update(OrderOffer)
            .where(and_(OrderOffer.order_id == order_id, OrderOffer.status == "offered"))
            .values(status="superseded", reason="order_cancelled", responded_at=datetime.now(timezone.utc))
            .execution_options(synchronize_session=False)
        )
    await db.commit()

    if new_status == order_state.CANCELLED and order.assigned_partner_id:
        from services.fms import fire_job_event
        await fire_job_event(db, order, "job.cancelled")

    # Send notification
    if new_status == order_state.IN_TRANSIT:
        await notify_user(order.merchant_id, "Delivery Started",
            f"Your order {order.tracking_code} is now in transit!", f"/track/{order.tracking_code}", db)

    return {"message": "Status updated", "status": new_status}


# PUT /api/orders/{order_id}/assign was removed: it set status 'matched' without a
# driver claim (no assigned_driver_id / delivery code), leaving a dead-end job.
# Drivers claim jobs via services.job_claim.claim_order (accept / negotiate / v1 dispatch).

@router.get("/api/track/{tracking_code}")
async def track_order(tracking_code: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Order).where(Order.tracking_code == tracking_code))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Get latest location
    loc_result = await db.execute(
        select(OrderLocation).where(OrderLocation.order_id == order.id)
        .order_by(OrderLocation.timestamp.desc()).limit(1)
    )
    location = loc_result.scalar_one_or_none()
    
    # Phase names used by the web tracking page; poll cadence is near real-time
    # (15s near pickup/drop-off, 25s en route, 30s otherwise — see driver_location)
    phase_map = {"nearby": "arriving", "approaching": "close", "en_route": "medium",
                 "far": "far", "very_far": "very_far"}
    phase = phase_map.get(location.phase) if location else None

    driver_info = None
    if order.assigned_driver_id:
        driver = await db.get(User, order.assigned_driver_id)
        if driver:
            driver_info = {
                "driver_name": (driver.full_name or "Driver").split(" ")[0],  # first name only (public page)
                "name": " ".join(p for p in (driver.vehicle_make, driver.vehicle_model_name) if p) or None,
                "type": driver.vehicle_type,
            }
    
    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "order_type": order.order_type,
        "pickup_location": {"city": order.pickup_city, "state": order.pickup_state},
        "delivery_location": {"city": order.delivery_city, "state": order.delivery_state},
        "pickup_city": order.pickup_city,
        "pickup_state": order.pickup_state,
        "delivery_city": order.delivery_city,
        "delivery_state": order.delivery_state,
        # Public page: progress only — exact GPS is for the sender / driver / recipient
        # (GET /api/orders/{id}/live, GET /api/track/{id}/location)
        "current_location": {
            "distance_km": location.distance_to_destination,
            "eta_minutes": location.eta_minutes
        } if location else None,
        "distance_km": round(location.distance_to_destination, 1) if location and location.distance_to_destination is not None else None,
        "eta_minutes": location.eta_minutes if location else None,
        "phase": phase,
        "poll_interval": tracking_poll_seconds(order, location),
        "asset": driver_info,
        "pickup_verified": bool(order.pickup_verified),
        "delivered_at": order.delivery_verified_at.isoformat() if order.delivery_verified_at else None,
        "created_at": order.created_at.isoformat() if order.created_at else None
    }


