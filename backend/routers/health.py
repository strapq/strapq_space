# /app/backend/routers/health.py
# Auto-extracted from server.py — Health endpoints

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


router = APIRouter(tags=['Health'])

# ==================== HEALTH CHECK ====================

@router.get("/api/health")
async def health_check():
    """Liveness + keep-alive target (Render health check, UptimeRobot / cron-job.org pings).
    No DB call: it must stay instant and must not count against Supabase connections."""
    return {"status": "healthy", "version": "2.0.0", "database": "postgresql"}


@router.head("/api/health", include_in_schema=False)
async def health_check_head():
    """HEAD variant — UptimeRobot's free monitors ping with HEAD by default."""
    return None


@router.get("/api/health/redis")
async def health_redis():
    """Debug: is the Redis / Render Key Value connection (REDIS_URL) working?
    configured=false means rate limits + cache run in-process (still fine on one instance)."""
    from services import redis_client
    ok = await redis_client.ping()
    return {"configured": bool(redis_client.REDIS_URL), "connected": bool(ok),
            "mode": "redis" if ok else "in-process"}


@router.get("/api/health/storage")
async def health_storage():
    """Debug: can the API reach the R2 buckets? Shows only 'ok' or an error code per bucket
    (NoSuchBucket, AccessDenied, InvalidAccessKeyId, SignatureDoesNotMatch, Unreachable …)."""
    from services import storage_service
    return await storage_service.check_buckets()


@router.get("/api/health/cors")
async def health_cors(request: Request):
    """Debug: shows which Origin this request came from and whether the API allows it."""
    from config import get_cors_origins, normalize_origin, CORS_ORIGIN_REGEX
    import re
    origin = request.headers.get("origin")
    allowed = get_cors_origins()
    ok = bool(origin) and (normalize_origin(origin) in allowed
                           or bool(CORS_ORIGIN_REGEX and re.fullmatch(CORS_ORIGIN_REGEX, origin)))
    return {"request_origin": origin, "allowed": ok, "allowed_origins": allowed,
            "origin_regex": CORS_ORIGIN_REGEX}


