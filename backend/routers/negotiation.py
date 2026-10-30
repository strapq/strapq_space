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


router = APIRouter(tags=['Negotiation'])

# ==================== PRICE NEGOTIATION (Independent Drivers) ====================


@router.post("/api/orders/{order_id}/negotiate")
async def start_or_counter_negotiation(
    order_id: str,
    body: NegotiationOfferRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Start or counter a price negotiation for an order.
    
    - If driver: creates a new negotiation or sends counter-offer
    - If merchant: sends counter-offer to driver's price
    - Max 3 rounds, expires after 30 minutes of inactivity
    """
    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    is_merchant = (order.merchant_id == user.id)
    is_driver = (user.active_role == "driver" and user.driver_type == "independent")
    
    if not is_merchant and not is_driver:
        raise HTTPException(status_code=403, detail="Only merchants and independent drivers can negotiate")
    
    if is_driver:
        # Check for existing negotiation by this driver on this order
        existing = await db.execute(
            select(PriceNegotiation).where(
                PriceNegotiation.order_id == order_id,
                PriceNegotiation.driver_id == user.id,
                PriceNegotiation.status.in_(["pending", "driver_countered", "merchant_countered"])
            )
        )
        negotiation = existing.scalar_one_or_none()
        
        if not negotiation:
            # New negotiation from driver
            negotiation = PriceNegotiation(
                order_id=order_id,
                driver_id=user.id,
                merchant_price=order.delivery_fee or order.total_price or 0,
                driver_price=body.price,
                latest_price=body.price,
                latest_by="driver",
                status="driver_countered",
                round_count=1,
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            )
            db.add(negotiation)
            await db.commit()
            
            # Notify merchant
            await notify_user(order.merchant_id, "Price Counter-Offer 💬",
                f"A driver offered ₦{body.price:,.0f} for delivery {order.tracking_code}",
                f"/orders/{order_id}", db)
            
            return {
                "negotiation_id": negotiation.id,
                "status": "driver_countered",
                "your_price": body.price,
                "merchant_price": negotiation.merchant_price,
                "round": 1
            }
        else:
            # Counter-offer from driver
            if negotiation.status != "merchant_countered":
                raise HTTPException(status_code=400, detail="Waiting for merchant response")
            if negotiation.round_count >= 3:
                raise HTTPException(status_code=400, detail="Maximum 3 negotiation rounds reached")
            
            negotiation.driver_price = body.price
            negotiation.latest_price = body.price
            negotiation.latest_by = "driver"
            negotiation.status = "driver_countered"
            negotiation.round_count += 1
            negotiation.expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
            
            await db.commit()
            
            await notify_user(order.merchant_id, "Counter-Offer Updated 💬",
                f"Driver countered with ₦{body.price:,.0f} (round {negotiation.round_count})",
                f"/orders/{order_id}", db)
            
            return {
                "negotiation_id": negotiation.id,
                "status": "driver_countered",
                "your_price": body.price,
                "round": negotiation.round_count
            }
    
    else:  # Merchant
        # Find active negotiation for this order
        neg_result = await db.execute(
            select(PriceNegotiation).where(
                PriceNegotiation.order_id == order_id,
                PriceNegotiation.status == "driver_countered"
            ).order_by(PriceNegotiation.updated_at.desc())
        )
        negotiation = neg_result.scalar_one_or_none()
        
        if not negotiation:
            raise HTTPException(status_code=404, detail="No active negotiation to counter")
        
        if negotiation.round_count >= 3:
            raise HTTPException(status_code=400, detail="Maximum 3 negotiation rounds reached")
        
        negotiation.merchant_price = body.price
        negotiation.latest_price = body.price
        negotiation.latest_by = "merchant"
        negotiation.status = "merchant_countered"
        negotiation.round_count += 1
        negotiation.expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        
        await db.commit()
        
        await notify_user(negotiation.driver_id, "Merchant Counter-Offer 💬",
            f"Merchant offered ₦{body.price:,.0f} for {order.tracking_code} (round {negotiation.round_count})",
            f"/driver", db)
        
        return {
            "negotiation_id": negotiation.id,
            "status": "merchant_countered",
            "your_price": body.price,
            "round": negotiation.round_count
        }


@router.post("/api/orders/{order_id}/negotiate/{negotiation_id}/accept")
async def accept_negotiation(
    order_id: str,
    negotiation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Accept the latest price in a negotiation. Both parties can accept."""
    negotiation = await db.get(PriceNegotiation, negotiation_id)
    if not negotiation or negotiation.order_id != order_id:
        raise HTTPException(status_code=404, detail="Negotiation not found")
    
    if negotiation.status in ("accepted", "declined", "expired"):
        raise HTTPException(status_code=400, detail=f"Negotiation already {negotiation.status}")
    
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    is_merchant = (order.merchant_id == user.id)
    is_driver = (negotiation.driver_id == user.id)
    
    if not is_merchant and not is_driver:
        raise HTTPException(status_code=403, detail="Not a party to this negotiation")
    
    # Accept the latest price
    from services.order_state import assert_transition, MATCHED
    if order.job_accepted_at or (order.assigned_driver_id and order.assigned_driver_id != negotiation.driver_id):
        raise HTTPException(status_code=409, detail="Another driver has already been assigned to this order")
    assert_transition(order.status, MATCHED)

    agreed_price = negotiation.latest_price
    negotiation.agreed_price = agreed_price
    negotiation.status = "accepted"
    
    # Update order with agreed price and assign driver
    order.delivery_fee = agreed_price
    order.assigned_driver_id = negotiation.driver_id
    order.status = "matched"
    order.job_offered_at = datetime.now(timezone.utc)
    
    await db.commit()
    
    # Notify the other party
    other_id = negotiation.driver_id if is_merchant else order.merchant_id
    await notify_user(other_id, "Price Agreed! ✅",
        f"₦{agreed_price:,.0f} agreed for {order.tracking_code}",
        f"/orders/{order_id}" if is_merchant else "/driver", db)
    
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
    """Decline/walk away from a negotiation."""
    negotiation = await db.get(PriceNegotiation, negotiation_id)
    if not negotiation or negotiation.order_id != order_id:
        raise HTTPException(status_code=404, detail="Negotiation not found")
    
    order = await db.get(Order, order_id)
    is_merchant = (order.merchant_id == user.id) if order else False
    is_driver = (negotiation.driver_id == user.id)
    
    if not is_merchant and not is_driver:
        raise HTTPException(status_code=403, detail="Not a party to this negotiation")
    
    negotiation.status = "declined"
    await db.commit()
    
    other_id = negotiation.driver_id if is_merchant else (order.merchant_id if order else None)
    if other_id:
        await notify_user(other_id, "Negotiation Declined",
            f"The negotiation for {order.tracking_code} was declined.",
            f"/orders/{order_id}", db)
    
    return {"status": "declined", "negotiation_id": negotiation_id}


@router.get("/api/orders/{order_id}/negotiations")
async def get_order_negotiations(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all negotiations for an order."""
    result = await db.execute(
        select(PriceNegotiation).where(PriceNegotiation.order_id == order_id)
        .order_by(PriceNegotiation.created_at.desc())
    )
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


