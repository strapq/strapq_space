# /app/backend/routers/slots.py
# Auto-extracted from server.py — Slots endpoints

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

import math

router = APIRouter(tags=['Slots'])

# ==================== SLOT REFERENCE ENDPOINT ====================

@router.get("/api/slots/reference")
async def get_slot_reference_endpoint(
    storage_category: str = Query(..., description="agricultural or non_agricultural"),
    perishable_type: str = Query(..., description="perishable or non_perishable")
):
    """Get visual reference for slot capacity based on 4-quadrant categorization"""
    return get_slot_reference(storage_category, perishable_type)


@router.get("/api/slots/matrix")
async def get_full_slot_matrix(
    storage_category: Optional[str] = None,
    perishable_type: Optional[str] = None
):
    """Get the complete slot matrix with all items and their slot values"""
    
    if storage_category and perishable_type:
        # Return specific quadrant
        matrix_key = f"{storage_category}_{perishable_type}"
        matrix_data = SLOT_MATRIX.get(matrix_key)
        if not matrix_data:
            raise HTTPException(status_code=404, detail="Invalid category combination")
        
        return {
            "quadrant": matrix_data["quadrant"],
            "category": storage_category,
            "perishable_type": perishable_type,
            "items": matrix_data["items"],
            "examples": matrix_data["examples"],
            "visual_proxy_options": VISUAL_PROXY_OPTIONS
        }
    
    # Return full matrix
    full_matrix = {}
    for key, data in SLOT_MATRIX.items():
        parts = key.split("_", 1)  # Split at first underscore
        category = parts[0]
        perishable = parts[1] if len(parts) > 1 else "non_perishable"
        
        full_matrix[key] = {
            "quadrant": data["quadrant"],
            "category": category,
            "perishable_type": perishable,
            "items": data["items"],
            "examples": data["examples"]
        }
    
    return {
        "matrix": full_matrix,
        "visual_proxy_options": VISUAL_PROXY_OPTIONS,
        "baseline": {
            "slot_area_sqm": 1,
            "benchmark": "1 Slot (1m²) safely holds 2 standard 50kg bags of rice tightly stacked"
        }
    }


@router.post("/api/slots/calculate")
async def calculate_slots_needed(
    item_name: str,
    quantity: int,
    storage_category: str,
    perishable_type: str,
    visual_proxy: Optional[str] = None  # For unlisted items
):
    """Calculate the number of slots needed for a given quantity of items"""
    
    matrix_key = f"{storage_category}_{perishable_type}"
    matrix_data = SLOT_MATRIX.get(matrix_key)
    
    if not matrix_data:
        raise HTTPException(status_code=400, detail="Invalid category combination")
    
    # Try to find the item in the matrix
    item_slot_value = None
    matched_item = None
    
    for item in matrix_data["items"]:
        if item_name.lower() in item["name"].lower() or item["name"].lower() in item_name.lower():
            item_slot_value = item["slot_value"]
            matched_item = item
            break
    
    # If not found, use visual proxy
    if item_slot_value is None:
        if visual_proxy:
            for proxy in VISUAL_PROXY_OPTIONS:
                if proxy["label"] == visual_proxy:
                    item_slot_value = proxy["slot_value"]
                    break
        
        if item_slot_value is None:
            # Default to medium size
            item_slot_value = 0.5
    
    # Calculate total slots needed
    total_slots = math.ceil(quantity * item_slot_value)
    items_per_slot = 1 / item_slot_value if item_slot_value < 1 else 1
    
    return {
        "item_name": item_name,
        "quantity": quantity,
        "item_slot_value": item_slot_value,
        "total_slots_needed": total_slots,
        "items_per_slot": round(items_per_slot, 2),
        "matched_item": matched_item["name"] if matched_item else None,
        "used_visual_proxy": visual_proxy if not matched_item else None,
        "reference": matched_item["reference"] if matched_item else f"1 Slot holds {round(items_per_slot)} items of this size"
    }


