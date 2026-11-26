# /app/backend/routers/external.py
# Auto-extracted from server.py — External API endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
import logging
from services.money import sub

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
from services.coverage import coverage_check, static_price


router = APIRouter(tags=['External API'])

# ==================== E-COMMERCE ROUTING API ====================

@router.post("/api/external/quote", deprecated=True)
async def get_delivery_quote(
    order_data: ExternalOrderRequest,
    api_key: APIKey = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db)
):
    """Get delivery quote for e-commerce checkout - The Automated Routing Logic"""
    
    # Get business user
    user_result = await db.execute(select(User).where(User.id == api_key.user_id))
    business = user_result.scalar_one_or_none()
    
    # Get connected partners
    connections_result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(and_(
            PartnerConnection.business_id == api_key.user_id,
            PartnerConnection.status == "approved",
            LogisticsPartner.is_active == True
        ))
        .order_by(PartnerConnection.priority_order)
    )
    connections = connections_result.all()
    
    if not connections:
        raise HTTPException(status_code=400, detail="No logistics partners connected")
    
    # Filter partners by coverage (states served, or a specific city route)
    route = dict(
        pickup_city=order_data.pickup_city, pickup_state=order_data.pickup_state,
        delivery_city=order_data.delivery_city, delivery_state=order_data.delivery_state,
    )
    qualified_partners = [
        (conn, partner) for conn, partner in connections
        if coverage_check(partner, strict=True, **route)[0]
    ]
    
    if not qualified_partners:
        raise HTTPException(status_code=400, detail="No partners cover this route")
    
    # Calculate prices for qualified partners
    quotes = []
    for conn, partner in qualified_partners:
        price = 0
        
        if partner.pricing_model == "static":
            # Static rate card: city route → state pair → intra/interstate → 2000
            price = static_price(partner, **route)
        else:
            # Dynamic pricing
            price = partner.base_drop_fee or 1000
            # Estimate distance (rough calculation)
            price += (partner.price_per_km or 100) * 10  # Assume 10km
            if order_data.slots_needed:
                price += (partner.price_per_slot or 50) * order_data.slots_needed
        
        quotes.append({
            "partner_id": partner.id,
            "partner_name": partner.business_name,
            "price": price,
            "priority_order": conn.priority_order
        })
    
    # Apply routing priority
    if api_key.routing_priority == "cheapest_first":
        quotes.sort(key=lambda x: x["price"])
    else:  # preferred_sequence
        quotes.sort(key=lambda x: x["priority_order"])
    
    best_quote = quotes[0]
    
    # Determine delivery fee based on cost bearer
    if api_key.delivery_cost_bearer == "business":
        # Business pays - check wallet
        if business.wallet_balance < best_quote["price"]:
            return {
                "delivery_fee": best_quote["price"],
                "error": "Insufficient wallet balance",
                "wallet_balance": business.wallet_balance
            }
        delivery_fee = 0  # Free for customer
    else:
        delivery_fee = best_quote["price"]
    
    return {
        "delivery_fee": delivery_fee,
        "carrier_price": best_quote["price"],
        "selected_partner": best_quote["partner_name"],
        "partner_id": best_quote["partner_id"],
        "all_quotes": quotes if len(quotes) > 1 else None,
        "cost_bearer": api_key.delivery_cost_bearer
    }

@router.post("/api/external/order", deprecated=True)
async def create_external_order(
    order_data: ExternalOrderRequest,
    partner_id: str = Query(...),
    api_key: APIKey = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db)
):
    """Create order from e-commerce platform - The Dispatch"""
    
    # Get quote first
    quote_response = await get_delivery_quote(order_data, api_key, db)
    if quote_response.get("error"):
        raise HTTPException(status_code=402, detail=quote_response["error"])
    quotes = quote_response.get("all_quotes") or [{
        "partner_id": quote_response["partner_id"],
        "price": quote_response["carrier_price"],
    }]
    chosen = next((q for q in quotes if q["partner_id"] == partner_id), None)
    if not chosen:
        raise HTTPException(status_code=400, detail="That partner doesn't cover this route")
    carrier_price = chosen["price"]
    # Customer-facing fee is 0 when the business bears delivery cost
    delivery_fee = 0 if api_key.delivery_cost_bearer == "business" else carrier_price
    
    # Create order
    tracking_code = generate_tracking_code()
    order = Order(
        merchant_id=api_key.user_id,
        order_type="delivery",
        tracking_code=tracking_code,
        items=list(order_data.items or []),
        pickup_address=order_data.pickup_address,
        pickup_city=order_data.pickup_city,
        pickup_state=order_data.pickup_state,
        delivery_address=order_data.delivery_address,
        delivery_city=order_data.delivery_city,
        delivery_state=order_data.delivery_state,
        notes=order_data.notes,
        delivery_fee=carrier_price,
        total_price=carrier_price,
        assigned_partner_id=partner_id,
        status="matched"
    )
    
    db.add(order)
    
    # Deduct from wallet if business bears cost
    if api_key.delivery_cost_bearer == "business" and carrier_price > 0:
        user_result = await db.execute(select(User).where(User.id == api_key.user_id))
        business = user_result.scalar_one_or_none()
        
        new_balance = sub(business.wallet_balance, carrier_price)
        await db.execute(
            update(User).where(User.id == api_key.user_id).values(wallet_balance=new_balance)
        )
        
        # Log transaction
        transaction = WalletTransaction(
            user_id=api_key.user_id,
            transaction_type="debit",
            amount=carrier_price,
            balance_after=new_balance,
            description=f"Delivery fee for order {tracking_code}",
            order_id=order.id
        )
        db.add(transaction)
    
    await db.commit()
    await db.refresh(order)
    
    # Notify partner
    partner_result = await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.id == partner_id)
    )
    partner = partner_result.scalar_one_or_none()
    if partner:
        await notify_user(partner.user_id, "New Order Received!",
            f"New delivery job from {order_data.pickup_city} to {order_data.delivery_city}",
            "/driver", db)
    
    return {
        "tracking_code": tracking_code,
        "order_id": order.id,
        "status": "matched",
        "delivery_fee": delivery_fee,
        "partner": partner.business_name if partner else None
    }


