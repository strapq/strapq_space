# /app/backend/routers/negotiation.py
# Auto-extracted from server.py — Negotiation endpoints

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
    OrderOffer,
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
    NEGOTIATION_TTL_MINUTES, NEGOTIATION_MAX_ROUNDS,
    logger
)
from services.trust_tier import (
    evaluate_trust_tier, get_user_stats, compute_tier_for_role,
    TIER_ORDER, TIER_LABELS, TIER_COLOURS
)
from services.commission import (
    create_dva_for_user, check_wallet_for_job, deduct_commission
)
from services.money import money
from services.job_claim import claim_order, ACTIVE_NEGOTIATION_STATUSES
from services.negotiation import driver_policy, active_negotiation, is_live, serialize, MIN_PRICE, counters_left, counters_used
from config import NEGOTIATION_MAX_COUNTERS, BOARD_NEGOTIATION_TTL_HOURS
from services.rate_limit import rate_limit
from services.matching import fill_offers
from services import upfront as upfront_rules


router = APIRouter(tags=['Negotiation'])

# ==================== PRICE NEGOTIATION (on top of driver offers) ====================
# Flow: a driver holding a live offer counters the offered fee → merchant accepts,
# counters or declines → … up to NEGOTIATION_MAX_ROUNDS. Accepting runs the same
# claim path as "Accept" (services/job_claim.py). Declining frees the driver's slot
# and the next-best driver is offered. Rules live in services/negotiation.py.


def _ttl(order: Order | None = None) -> datetime:
    """Instant jobs: a few minutes. 'Later' (board) jobs: nobody is waiting, so hours."""
    if order is not None and order.is_instant is False:
        return datetime.now(timezone.utc) + timedelta(hours=BOARD_NEGOTIATION_TTL_HOURS)
    return datetime.now(timezone.utc) + timedelta(minutes=NEGOTIATION_TTL_MINUTES)


async def _live_offer(db: AsyncSession, order_id: str, driver_id: str) -> OrderOffer | None:
    return (await db.execute(
        select(OrderOffer).where(and_(
            OrderOffer.order_id == order_id,
            OrderOffer.driver_id == driver_id,
            OrderOffer.status == "offered",
        ))
    )).scalar_one_or_none()


async def _ensure_open(db: AsyncSession, negotiation: PriceNegotiation) -> None:
    """409 if the negotiation is closed or has run past its expiry (and mark it expired)."""
    if negotiation.status not in ACTIVE_NEGOTIATION_STATUSES:
        raise HTTPException(status_code=409, detail=f"Negotiation already {negotiation.status}")
    if not is_live(negotiation):
        negotiation.status = "expired"
        await db.commit()
        raise HTTPException(status_code=409, detail="This negotiation has expired")


def _validate_price(price: float) -> float:
    price = money(price)
    if price < MIN_PRICE:
        raise HTTPException(status_code=400, detail=f"Minimum delivery price is ₦{MIN_PRICE:,.0f}")
    return price


@router.post("/api/orders/{order_id}/negotiate", dependencies=[Depends(rate_limit("negotiate", 20, 60))])
async def start_or_counter_negotiation(
    order_id: str,
    body: NegotiationOfferRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Start or counter a price negotiation for an order.

    - Driver (must hold a live offer): opens a negotiation or counters the merchant
    - Merchant: counters a driver's price (pass negotiation_id when several drivers are negotiating)
    - Max 3 rounds; each round expires after NEGOTIATION_TTL_MINUTES of inactivity
    """
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.job_accepted_at or order.status in ("delivered", "cancelled", "completed"):
        raise HTTPException(status_code=409, detail="This order has already been taken")

    price = _validate_price(body.price)
    is_merchant = (order.merchant_id == user.id)
    upfront = upfront_rules.normalize(body.upfront_percent) if not is_merchant else None

    if not is_merchant:
        # ── Driver ──
        if not await _live_offer(db, order_id, user.id):
            raise HTTPException(status_code=403, detail="You can only negotiate on jobs offered to you")
        policy = await driver_policy(db, order, user)
        if not policy["allowed"]:
            raise HTTPException(status_code=403, detail=policy["reason"] or "Negotiation is not allowed for this job")
        if policy["max_price"] is not None and price > policy["max_price"]:
            raise HTTPException(
                status_code=400,
                detail=f"Maximum you can ask for this job is ₦{policy['max_price']:,.0f}",
            )

        negotiation = await active_negotiation(db, order_id, user.id)
        if negotiation:
            await _ensure_open(db, negotiation)

        if not negotiation:
            if body.upfront_percent is None:      # not stated: keep the order's condition (return trips)
                upfront = order.upfront_percent
            negotiation = PriceNegotiation(
                order_id=order_id,
                driver_id=user.id,
                merchant_price=order.delivery_fee or order.total_price or 0,
                driver_price=price,
                latest_price=price,
                latest_by="driver",
                status="driver_countered",
                round_count=1,
                merchant_counters=0,
                driver_counters=0,
                expires_at=_ttl(order),
                upfront_percent=upfront,
            )
            db.add(negotiation)
            await db.commit()

            up_note = f" with {upfront_rules.label(price, upfront)}" if upfront else ""
            await notify_user(order.merchant_id, "Price Counter-Offer 💬",
                f"{user.full_name or 'A driver'} asked ₦{price:,.0f}{up_note} for delivery {order.tracking_code}",
                f"/orders/{order_id}", db)

            return {
                "negotiation_id": negotiation.id,
                "status": "driver_countered",
                "your_price": price,
                "merchant_price": float(negotiation.merchant_price or 0),
                "round": 1,
                "negotiation": serialize(negotiation, "driver"),
            }

        if negotiation.status != "merchant_countered":
            raise HTTPException(status_code=400, detail="Waiting for merchant response")
        if counters_left(negotiation, "driver") <= 0:
            raise HTTPException(status_code=400, detail=f"You've used your {NEGOTIATION_MAX_COUNTERS} counter-offers — accept or decline")

        negotiation.driver_price = price
        negotiation.latest_price = price
        negotiation.latest_by = "driver"
        negotiation.status = "driver_countered"
        negotiation.driver_counters = counters_used(negotiation, "driver") + 1
        negotiation.round_count = (negotiation.round_count or 0) + 1
        negotiation.expires_at = _ttl(order)
        if body.upfront_percent is not None:          # omitted = keep the previous condition
            negotiation.upfront_percent = upfront
        await db.commit()

        up_note = f" + {upfront_rules.label(price, negotiation.upfront_percent)}" if negotiation.upfront_percent else ""
        await notify_user(order.merchant_id, "Counter-Offer Updated 💬",
            f"Driver countered with ₦{price:,.0f}{up_note} (counter {negotiation.driver_counters}/{NEGOTIATION_MAX_COUNTERS})",
            f"/orders/{order_id}", db)

        return {
            "negotiation_id": negotiation.id,
            "status": "driver_countered",
            "your_price": price,
            "round": negotiation.round_count,
            "negotiation": serialize(negotiation, "driver"),
        }

    # ── Merchant ──
    query = select(PriceNegotiation).where(
        PriceNegotiation.order_id == order_id,
        PriceNegotiation.status == "driver_countered",
    )
    if body.negotiation_id:
        query = query.where(PriceNegotiation.id == body.negotiation_id)
    negotiation = (await db.execute(
        query.order_by(PriceNegotiation.updated_at.desc()).limit(1)
    )).scalars().first()

    if not negotiation:
        raise HTTPException(status_code=404, detail="No active negotiation to counter")
    await _ensure_open(db, negotiation)
    if counters_left(negotiation, "merchant") <= 0:
        raise HTTPException(status_code=400, detail=f"You've used your {NEGOTIATION_MAX_COUNTERS} counter-offers — accept or decline")

    negotiation.merchant_price = price
    negotiation.latest_price = price
    negotiation.latest_by = "merchant"
    negotiation.status = "merchant_countered"
    negotiation.merchant_counters = counters_used(negotiation, "merchant") + 1
    negotiation.round_count = (negotiation.round_count or 0) + 1
    negotiation.expires_at = _ttl(order)
    await db.commit()

    await notify_user(negotiation.driver_id, "Sender Counter-Offer 💬",
        f"Sender offered ₦{price:,.0f} for {order.tracking_code} (counter {negotiation.merchant_counters}/{NEGOTIATION_MAX_COUNTERS})",
        f"/driver", db)

    return {
        "negotiation_id": negotiation.id,
        "status": "merchant_countered",
        "your_price": price,
        "round": negotiation.round_count,
        "negotiation": serialize(negotiation, "merchant"),
    }


@router.post("/api/orders/{order_id}/negotiate/{negotiation_id}/accept")
async def accept_negotiation(
    order_id: str,
    negotiation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Accept the other party's latest price. The driver gets the job at that price."""
    negotiation = await db.get(PriceNegotiation, negotiation_id)
    if not negotiation or negotiation.order_id != order_id:
        raise HTTPException(status_code=404, detail="Negotiation not found")

    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    is_merchant = (order.merchant_id == user.id)
    is_driver = (negotiation.driver_id == user.id)
    if not is_merchant and not is_driver:
        raise HTTPException(status_code=403, detail="Not a party to this negotiation")

    await _ensure_open(db, negotiation)
    if (is_merchant and negotiation.latest_by != "driver") or (is_driver and negotiation.latest_by != "merchant"):
        raise HTTPException(status_code=400, detail="Waiting for the other party to respond to your price")

    driver = user if is_driver else await db.get(User, negotiation.driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    agreed_price = float(negotiation.latest_price)
    try:
        await claim_order(db, order_id=order_id, driver=driver,
                          agreed_price=agreed_price, negotiation_id=negotiation.id,
                          upfront_percent=negotiation.upfront_percent or 0)
    except HTTPException as e:
        if is_merchant and e.status_code in (402, 403, 409) and "already accepted" not in str(e.detail):
            raise HTTPException(status_code=409, detail="This driver can't take the job right now. Try another driver.")
        raise

    negotiation = await db.get(PriceNegotiation, negotiation_id)
    negotiation.agreed_price = agreed_price
    negotiation.status = "accepted"
    await db.commit()

    # Notify the other party
    other_id = negotiation.driver_id if is_merchant else order.merchant_id
    await notify_user(other_id, "Price Agreed! ✅",
        f"₦{agreed_price:,.0f} agreed for {order.tracking_code}",
        "/driver" if is_merchant else f"/orders/{order_id}", db)

    return {
        "status": "accepted",
        "agreed_price": agreed_price,
        "tracking_code": order.tracking_code,
        "driver_id": negotiation.driver_id
    }


@router.post("/api/orders/{order_id}/negotiate/{negotiation_id}/decline")
async def decline_negotiation(
    order_id: str,
    negotiation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Walk away from a negotiation. The driver's slot is freed and the next-best driver is offered."""
    negotiation = await db.get(PriceNegotiation, negotiation_id)
    if not negotiation or negotiation.order_id != order_id:
        raise HTTPException(status_code=404, detail="Negotiation not found")

    order = await db.get(Order, order_id)
    is_merchant = (order.merchant_id == user.id) if order else False
    is_driver = (negotiation.driver_id == user.id)

    if not is_merchant and not is_driver:
        raise HTTPException(status_code=403, detail="Not a party to this negotiation")
    if negotiation.status not in ACTIVE_NEGOTIATION_STATUSES:
        raise HTTPException(status_code=409, detail=f"Negotiation already {negotiation.status}")

    now = datetime.now(timezone.utc)
    negotiation.status = "declined"
    offer = await _live_offer(db, order_id, negotiation.driver_id)
    if offer:
        offer.status = "removed" if is_merchant else "rejected"
        offer.reason = "price_declined"
        offer.responded_at = now
    await db.commit()

    replacements = 0
    if order and offer and not order.job_accepted_at:
        result = await fill_offers(order, db)
        replacements = len(result["new"])

    other_id = negotiation.driver_id if is_merchant else (order.merchant_id if order else None)
    if other_id and order:
        await notify_user(other_id, "Negotiation Declined",
            f"The price negotiation for {order.tracking_code} was declined.",
            "/driver" if is_merchant else f"/orders/{order_id}", db)

    return {"status": "declined", "negotiation_id": negotiation_id, "replacements_offered": replacements}


@router.get("/api/orders/{order_id}/negotiations")
async def get_order_negotiations(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """All negotiations for an order (merchant), or the caller's own (driver)."""
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    query = select(PriceNegotiation).where(PriceNegotiation.order_id == order_id)
    if order.merchant_id != user.id and "admin" not in (user.roles or []):
        query = query.where(PriceNegotiation.driver_id == user.id)
    result = await db.execute(query.order_by(PriceNegotiation.created_at.desc()))
    negotiations = result.scalars().all()

    return {"negotiations": [{
        "id": n.id,
        "driver_id": n.driver_id,
        "merchant_price": n.merchant_price,
        "driver_price": n.driver_price,
        "agreed_price": n.agreed_price,
        "latest_price": n.latest_price,
        "latest_by": n.latest_by,
        "status": n.status,
        "round_count": n.round_count,
        "expires_at": n.expires_at.isoformat() if n.expires_at else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    } for n in negotiations]}
