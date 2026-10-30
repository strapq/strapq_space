# /app/backend/routers/qr.py
# Auto-extracted from server.py â€” QR Handshake endpoints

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
import secrets
import hashlib

router = APIRouter(tags=['QR Handshake'])

# ==================== QR HANDSHAKE (RETIRED) ====================
# The old QR codes were deterministic (hard-coded secret), the delivery code was
# returned to the driver, and verify-qr had no party check â€” anyone could mark
# any order delivered and trigger commission. Replaced by routers/handover.py:
#   pickup   â†’ POST /api/orders/{id}/pickup  +  POST /api/orders/{id}/pickup/confirm
#   delivery â†’ GET  /api/orders/{id}/delivery-code (recipient)  +  POST /api/orders/{id}/deliver (driver)

_GONE_DETAIL = {
    "message": "QR handshake has been retired.",
    "pickup": "POST /api/orders/{order_id}/pickup, then POST /api/orders/{order_id}/pickup/confirm",
    "delivery": "GET /api/orders/{order_id}/delivery-code (recipient), POST /api/orders/{order_id}/deliver (driver)",
}


@router.get("/api/orders/{order_id}/qr-codes", deprecated=True)
async def get_qr_codes(order_id: str, user: User = Depends(get_current_user)):
    raise HTTPException(status_code=410, detail=_GONE_DETAIL)


@router.post("/api/orders/{order_id}/verify-qr", deprecated=True)
async def verify_qr_code(order_id: str, user: User = Depends(get_current_user)):
    raise HTTPException(status_code=410, detail=_GONE_DETAIL)
