# /app/backend/routers/geocoding.py
# Auto-extracted from server.py — Geocoding endpoints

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

import httpx

router = APIRouter(tags=['Geocoding'])

# ==================== GEOCODING ====================
# Uses Nominatim (OpenStreetMap) — free, no API key, Nigerian address bias

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_HEADERS = {
    "User-Agent": "strapQ/1.0 (logistics@strapq.com)",
    "Accept-Language": "en",
}

async def geocode_address(address: str, city: str = "", state: str = "", country: str = "Nigeria") -> dict:
    """
    Convert a text address to lat/lng using Nominatim (OpenStreetMap).
    Returns {"lat": float, "lng": float, "display_name": str} or None if not found.
    Accuracy: street-level for well-formed Nigerian addresses.
    """
    query = ", ".join(filter(None, [address, city, state, country]))
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(NOMINATIM_URL, params={
                "q": query,
                "format": "json",
                "limit": 1,
                "countrycodes": "ng",   # Nigeria bias for faster, more accurate results
                "addressdetails": 1,
            }, headers=NOMINATIM_HEADERS)
            results = resp.json()
            if results:
                r = results[0]
                return {
                    "lat": float(r["lat"]),
                    "lng": float(r["lon"]),
                    "display_name": r.get("display_name", ""),
                    "accuracy": r.get("type", "unknown"),  # e.g. "road", "suburb", "house"
                }
    except Exception as e:
        logger.warning(f"Geocoding failed for '{query}': {e}")
    return None


@router.post("/api/geocode")
async def geocode_endpoint(
    address: str = Query(...),
    city: str = Query(""),
    state: str = Query("")
):
    """
    Convert a Nigerian address to lat/lng coordinates.
    Returns lat, lng, display_name and accuracy level.
    The frontend calls this when user types an address during asset or order creation.
    """
    result = await geocode_address(address, city, state)
    if not result:
        raise HTTPException(status_code=404, detail="Address not found. Try being more specific (e.g. include street number and LGA).")
    return result


