# /app/backend/routers/verification.py
# Auto-extracted from server.py — Verification endpoints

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


router = APIRouter(tags=['Verification'])

# ==================== VERIFICATION & IDENTITY ENDPOINTS ====================


@router.post("/api/verification/submit")
async def submit_verification(
    body: VerificationSubmitRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Submit identity verification documents for admin review.
    
    Requirements by role:
    - Merchant (registered): director_name, nin_doc_url, nin_number, cac_number (optional)
    - Merchant (unregistered): nin_doc_url, nin_number, selfie
    - Logistics Provider: director_name, nin_doc_url, nin_number, cac_number
    - Independent Driver: nin_doc_url, nin_number, selfie, licence_number
    - Managed Driver: nin_doc_url, nin_number, selfie
    - Basic User: No verification needed
    """
    role = user.active_role or user.intended_role or "merchant"
    
    if role == "basic":
        return {"message": "No verification required for basic users"}
    
    # Update user verification fields
    if body.director_name is not None:
        user.director_name = body.director_name
    if body.nin_number is not None:
        user.nin_number = body.nin_number
    if body.nin_doc_url is not None:
        user.nin_doc_url = body.nin_doc_url
    if body.cac_number is not None:
        user.cac_number = body.cac_number
    if body.licence_number is not None:
        user.licence_number = body.licence_number
    if body.selfie_photo_url is not None:
        user.selfie_photo_url = body.selfie_photo_url
        user.selfie_verified_at = datetime.now(timezone.utc)
    if body.selfie_liveness_passed is not None:
        user.selfie_liveness_passed = body.selfie_liveness_passed
    
    user.verification_status = "under_review"
    user.verification_submitted_at = datetime.now(timezone.utc)
    
    await db.commit()
    
    return {
        "status": "under_review",
        "message": "Documents submitted for admin review. You'll be notified once reviewed.",
        "submitted_at": user.verification_submitted_at.isoformat()
    }


@router.get("/api/verification/status")
async def get_verification_status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get current verification status and what's been submitted."""
    return {
        "verification_status": user.verification_status,
        "submitted_at": user.verification_submitted_at.isoformat() if user.verification_submitted_at else None,
        "reviewed_at": user.verification_reviewed_at.isoformat() if user.verification_reviewed_at else None,
        "reject_reason": user.verification_reject_reason,
        "documents": {
            "director_name": user.director_name,
            "nin_number": "****" + user.nin_number[-4:] if user.nin_number and len(user.nin_number) >= 4 else None,
            "nin_doc_uploaded": bool(user.nin_doc_url),
            "cac_number": user.cac_number,
            "licence_number": user.licence_number,
            "selfie_uploaded": bool(user.selfie_photo_url),
            "selfie_liveness_passed": user.selfie_liveness_passed,
        }
    }


