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
from models import OrderOffer


router = APIRouter(tags=['Orders'])

# ==================== ORDER ENDPOINTS ====================

@router.get("/api/orders")
async def get_orders(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Order).where(Order.merchant_id == user.id).order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    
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
        "paid": o.paid,
        "created_at": o.created_at.isoformat() if o.created_at else None
    } for o in orders]

@router.post("/api/orders")
async def create_order(
    order_data: OrderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    tracking_code = generate_tracking_code()
    
    # Calculate price
    total_price = 0
    if order_data.order_type == "storage" and order_data.slots_needed:
        # Default rate: 500 per slot per day
        total_price = order_data.slots_needed * 500 * (order_data.storage_duration_days or 1)
    
    order = Order(
        merchant_id=user.id,
        order_type=order_data.order_type,
        tracking_code=tracking_code,
        items=[item.dict() for item in order_data.items],
        pickup_address=order_data.pickup_location.address if order_data.pickup_location else None,
        pickup_city=order_data.pickup_location.city if order_data.pickup_location else None,
        pickup_state=order_data.pickup_location.state if order_data.pickup_location else None,
        pickup_lat=order_data.pickup_location.lat if order_data.pickup_location else None,
        pickup_lng=order_data.pickup_location.lng if order_data.pickup_location else None,
        delivery_address=order_data.delivery_location.address if order_data.delivery_location else None,
        delivery_city=order_data.delivery_location.city if order_data.delivery_location else None,
        delivery_state=order_data.delivery_location.state if order_data.delivery_location else None,
        delivery_lat=order_data.delivery_location.lat if order_data.delivery_location else None,
        delivery_lng=order_data.delivery_location.lng if order_data.delivery_location else None,
        storage_duration_days=order_data.storage_duration_days,
        slots_booked=order_data.slots_needed,
        total_price=total_price,
        notes=order_data.notes,
        preferred_date=order_data.preferred_date
    )
    
    db.add(order)
    await db.commit()
    await db.refresh(order)
    
    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "total_price": order.total_price,
        "message": "Order created successfully"
    }

@router.post("/api/orders/match")
async def match_order(
    order_data: OrderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Find matching assets/drivers for an order using intelligent scoring.

    For delivery orders: uses proximity-based driver matching with scoring
    (proximity 40%, rating 25%, trust tier 20%, completion rate 15%).
    Only returns verified, online, onboarded drivers within 50km.

    For storage orders: uses existing asset-based matching (4-quadrant filter).
    """

    # ── DELIVERY ORDERS: top-3 drivers in the pickup city ──
    if order_data.order_type in ("delivery", "logistics"):
        pickup_lat = order_data.pickup_location.lat if order_data.pickup_location else None
        pickup_lng = order_data.pickup_location.lng if order_data.pickup_location else None

        if pickup_lat is None or pickup_lng is None:
            raise HTTPException(
                status_code=400,
                detail="Pickup coordinates (lat, lng) are required for delivery matching"
            )

        typed_city = order_data.pickup_location.city if order_data.pickup_location else None
        city_keys, city = await match_city_keys(pickup_lat, pickup_lng, typed_city)

        drivers = await find_eligible_drivers(
            pickup_lat=pickup_lat,
            pickup_lng=pickup_lng,
            order_type=order_data.order_type,
            is_instant=order_data.is_instant if order_data.is_instant is not None else True,
            state=order_data.pickup_location.state if order_data.pickup_location else None,
            city_keys=city_keys or None,
            exclude_driver_ids=order_data.exclude_driver_ids or [],
            limit=OFFER_TARGET,
            db=db,
        )

        return {
            "matches": [public_driver_view(d) for d in drivers],
            "count": len(drivers),
            "target": OFFER_TARGET,
            "city": city,
            "match_type": "driver_scored",
        }

    # ── STORAGE ORDERS: asset-based matching (existing logic) ──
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
        query = query.where(Asset.asset_type.in_(["truck", "minivan", "bike", "drone", "tanker"]))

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


@router.post("/api/orders/auto-dispatch")
async def auto_dispatch(
    order_data: OrderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    One-click: create order + auto-assign to top 3 scored drivers simultaneously.

    First driver to accept wins. Others' offers are cancelled.
    If all reject, auto-reassigns to the next batch.

    Returns the order + list of notified drivers.
    """
    tracking_code = generate_tracking_code()

    # Calculate price
    total_price = 0
    if order_data.order_type == "storage" and order_data.slots_needed:
        total_price = order_data.slots_needed * 500 * (order_data.storage_duration_days or 1)

    order = Order(
        merchant_id=user.id,
        order_type=order_data.order_type,
        tracking_code=tracking_code,
        items=[item.dict() for item in order_data.items],
        pickup_address=order_data.pickup_location.address if order_data.pickup_location else None,
        pickup_city=order_data.pickup_location.city if order_data.pickup_location else None,
        pickup_state=order_data.pickup_location.state if order_data.pickup_location else None,
        pickup_lat=order_data.pickup_location.lat if order_data.pickup_location else None,
        pickup_lng=order_data.pickup_location.lng if order_data.pickup_location else None,
        delivery_address=order_data.delivery_location.address if order_data.delivery_location else None,
        delivery_city=order_data.delivery_location.city if order_data.delivery_location else None,
        delivery_state=order_data.delivery_location.state if order_data.delivery_location else None,
        delivery_lat=order_data.delivery_location.lat if order_data.delivery_location else None,
        delivery_lng=order_data.delivery_location.lng if order_data.delivery_location else None,
        storage_duration_days=order_data.storage_duration_days,
        slots_booked=order_data.slots_needed,
        total_price=total_price,
        notes=order_data.notes,
        preferred_date=order_data.preferred_date,
        is_instant=order_data.is_instant if order_data.is_instant is not None else True,
    )

    db.add(order)
    await db.commit()
    await db.refresh(order)

    # Offer to the top 3 drivers in the pickup city, skipping any the merchant removed
    result = await fill_offers(order, db, exclude_driver_ids=order_data.exclude_driver_ids or [])
    drivers = result["new"]

    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "total_price": order.total_price,
        "city": result["city"],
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

async def _merchant_order(order_id: str, user: User, db: AsyncSession) -> Order:
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.merchant_id != user.id and "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Not authorized for this order")
    return order


@router.get("/api/orders/{order_id}/offers")
async def get_order_offers(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Live driver recommendations (up to 3), the accepted driver, and offer history."""
    order = await _merchant_order(order_id, user, db)
    return await serialize_order_offers(order, db)


@router.post("/api/orders/{order_id}/offers/{offer_id}/remove")
async def remove_order_offer(
    order_id: str,
    offer_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Merchant rejects a recommended driver. The next-best driver in the city fills the slot."""
    order = await _merchant_order(order_id, user, db)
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
    await db.commit()

    result = await fill_offers(order, db)
    payload = await serialize_order_offers(order, db)
    payload["replacements_offered"] = len(result["new"])
    return payload


@router.post("/api/orders/{order_id}/offers/refill")
async def refill_order_offers(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """'Search again': top the order back up to 3 live offers (e.g. after drivers come online)."""
    order = await _merchant_order(order_id, user, db)
    result = await fill_offers(order, db)
    payload = await serialize_order_offers(order, db)
    payload["replacements_offered"] = len(result["new"])
    return payload

@router.put("/api/orders/{order_id}/status")
async def update_order_status(
    order_id: str,
    new_status: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check authorization
    is_merchant = order.merchant_id == user.id
    is_provider = False
    
    if order.assigned_assets:
        provider_check = await db.execute(
            select(Asset).where(and_(
                Asset.id.in_(order.assigned_assets),
                Asset.owner_id == user.id
            ))
        )
        is_provider = provider_check.scalar_one_or_none() is not None
    
    if not is_merchant and not is_provider:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    await db.execute(update(Order).where(Order.id == order_id).values(status=new_status))
    await db.commit()
    
    # Send notification
    if new_status == "in_transit":
        await notify_user(order.merchant_id, "Delivery Started",
            f"Your order {order.tracking_code} is now in transit!", f"/track/{order.tracking_code}", db)
    elif new_status == "delivered":
        await notify_user(order.merchant_id, "Delivery Complete",
            f"Your order {order.tracking_code} has been delivered!", "/orders", db)
        # Auto-evaluate trust tier for merchant, driver, and provider on delivery
        await evaluate_trust_tier(order.merchant_id, db)
        if order.assigned_driver_id:
            await evaluate_trust_tier(order.assigned_driver_id, db)

            # Complete the trip log and set driver back to online
            trip_result = await db.execute(
                select(DriverTrip).where(
                    and_(
                        DriverTrip.order_id == order.id,
                        DriverTrip.driver_id == order.assigned_driver_id,
                        DriverTrip.status == "started",
                    )
                )
            )
            trip = trip_result.scalar_one_or_none()
            if trip:
                now = datetime.now(timezone.utc)
                duration = (now - trip.started_at).total_seconds() / 60 if trip.started_at else None
                distance = None
                if trip.pickup_lat and trip.pickup_lng and trip.dropoff_lat and trip.dropoff_lng:
                    distance = calculate_distance(trip.pickup_lat, trip.pickup_lng, trip.dropoff_lat, trip.dropoff_lng)

                trip.status = "completed"
                trip.completed_at = now
                trip.duration_minutes = round(duration, 1) if duration else None
                trip.distance_km = round(distance, 2) if distance else None
                trip.earnings = order.delivery_fee or order.total_price or 0

            # Set driver back to online
            driver = await db.get(User, order.assigned_driver_id)
            if driver:
                driver.driver_status = "online"
                driver.total_trips = (driver.total_trips or 0) + 1
                if trip and trip.distance_km:
                    driver.total_distance_km = (driver.total_distance_km or 0) + trip.distance_km

        # Deduct StrapQ commission from driver/provider wallet
        await db.refresh(order)
        await deduct_commission(order, db)
    
    return {"message": "Status updated", "status": new_status}


@router.put("/api/orders/{order_id}/assign")
async def assign_order(
    order_id: str,
    asset_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.merchant_id != user.id:
        raise HTTPException(status_code=403, detail="Only merchant can assign")
    
    asset_result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.status == "available"))
    )
    asset = asset_result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or not available")
    
    # Assign
    await db.execute(update(Order).where(Order.id == order_id).values(
        assigned_assets=[asset_id], status="matched"
    ))
    await db.execute(update(Asset).where(Asset.id == asset_id).values(status="busy"))
    await db.commit()
    
    # Notify provider
    await notify_user(asset.owner_id, "New Job Assigned!",
        f"You have a new {order.order_type} job: {order.tracking_code}", "/driver", db)
    
    return {"message": "Order assigned", "asset_id": asset_id, "status": "matched"}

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
    
    return {
        "tracking_code": order.tracking_code,
        "status": order.status,
        "order_type": order.order_type,
        "pickup_location": {"city": order.pickup_city, "state": order.pickup_state},
        "delivery_location": {"city": order.delivery_city, "state": order.delivery_state},
        "current_location": {
            "lat": location.lat,
            "lng": location.lng,
            "speed": location.speed,
            "heading": location.heading,
            "distance_km": location.distance_to_destination,
            "eta_minutes": location.eta_minutes
        } if location else None,
        "created_at": order.created_at.isoformat() if order.created_at else None
    }


