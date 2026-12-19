# /app/backend/routers/payments.py
# Auto-extracted from server.py — Payments endpoints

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

import uuid
import httpx
from services.money import to_kobo
from services.commission import require_wallet_email

router = APIRouter(tags=['Payments'])

# ==================== PAYMENT ENDPOINTS ====================

@router.post("/api/payments/initialize")
async def initialize_payment(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    order_result = await db.execute(
        select(Order).where(and_(Order.id == order_id, Order.merchant_id == user.id))
    )
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.paid:
        raise HTTPException(status_code=400, detail="Order already paid")
    
    require_wallet_email(user)
    reference = f"ord_{uuid.uuid4().hex[:12]}"
    
    payment = Payment(
        user_id=user.id,
        order_id=order_id,
        reference=reference,
        amount=order.total_price,
        payment_type="order"
    )
    db.add(payment)
    await db.commit()
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.paystack.co/transaction/initialize",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
            json={
                "email": user.email,
                "amount": to_kobo(order.total_price),
                "reference": reference,
                "metadata": {"order_id": order_id}
            }
        )
        data = response.json()
    
    if not data.get("status"):
        raise HTTPException(status_code=400, detail="Payment initialization failed")
    
    return {
        "authorization_url": data["data"]["authorization_url"],
        "reference": reference,
        "amount": order.total_price
    }

@router.get("/api/payments/verify/{reference}")
async def verify_payment(
    reference: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    payment_result = await db.execute(
        select(Payment).where(and_(
            Payment.reference == reference,
            Payment.user_id == user.id
        ))
    )
    payment = payment_result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    
    if payment.status == "success":
        return {"status": "success", "message": "Already verified"}
    
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        )
        data = response.json()
    
    # P0-3: same idempotent, amount-checked path as the Paystack webhook
    from services.ledger import complete_payment
    outcome = await complete_payment(db, reference, data.get("data") or {}, source="verify")
    if outcome["status"] in ("success", "already_processed"):
        return {"status": "success", "message": "Payment verified"}
    if outcome["status"] == "amount_mismatch":
        raise HTTPException(status_code=400, detail="Amount paid does not match the order amount. Please contact support.")
    
    return {"status": "pending", "message": "Payment not yet confirmed"}


