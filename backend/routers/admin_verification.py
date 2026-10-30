# /app/backend/routers/admin_verification.py
# Auto-extracted from server.py — Admin endpoints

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


router = APIRouter(tags=['Admin'])

# ==================== ADMIN VERIFICATION REVIEW ====================

@router.get("/api/admin/verifications")
async def admin_get_verification_queue(
    status_filter: Optional[str] = "under_review",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin: Get users awaiting verification review."""
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    query = select(User).where(User.verification_status == status_filter)
    if status_filter == "all":
        query = select(User).where(User.verification_status != "pending")
    
    result = await db.execute(query.order_by(User.verification_submitted_at.desc()))
    users = result.scalars().all()

    # Private docs are stored as "private:<key>" refs — resolve to short-lived signed URLs
    def _safe_signed(url, resource_type="image"):
        from services.storage_service import resolve_url
        return resolve_url(url)

    return {"verifications": [{
        "id": u.id,
        "full_name": u.full_name,
        "email": u.email,
        "role": u.active_role,
        "driver_type": u.driver_type,
        "verification_status": u.verification_status,
        "submitted_at": u.verification_submitted_at.isoformat() if u.verification_submitted_at else None,
        "documents": {
            "director_name": u.director_name,
            "nin_number": u.nin_number,
            "nin_doc_url": _safe_signed(u.nin_doc_url),
            "cac_number": u.cac_number,
            "licence_number": u.licence_number,
            "selfie_photo_url": _safe_signed(u.selfie_photo_url),
            "selfie_liveness_passed": u.selfie_liveness_passed,
        }
    } for u in users]}


@router.post("/api/admin/verifications/{user_id}/review")
async def admin_review_verification(
    user_id: str,
    body: AdminVerificationAction,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin: Approve, reject, or partially approve a user's verification."""
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    
    now = datetime.now(timezone.utc)
    
    if body.action == "approve":
        target.verification_status = "verified"
        target.kyc_verified = True
        target.identity_verified = True
        target.verification_reviewed_at = now
        target.verification_reviewed_by = user.id
        target.verification_reject_reason = None
        
        await notify_user(user_id, "Verification Approved! ✅",
            "Your identity has been verified. You now have full access.",
            "/dashboard", db)
    
    elif body.action == "reject":
        if not body.reject_reason:
            raise HTTPException(status_code=400, detail="Rejection reason is required")
        
        target.verification_status = "rejected"
        target.verification_reviewed_at = now
        target.verification_reviewed_by = user.id
        target.verification_reject_reason = body.reject_reason
        
        await notify_user(user_id, "Verification Update ⚠️",
            f"Your verification was not approved: {body.reject_reason}. Please re-submit.",
            "/verification", db)
    
    elif body.action == "partial_approve":
        target.verification_status = "under_review"  # Stays in review
        target.verification_reviewed_at = now
        target.verification_reviewed_by = user.id
        target.verification_reject_reason = body.reject_reason  # What needs fixing
        
        await notify_user(user_id, "Verification Partially Approved",
            f"Some documents need attention: {body.reject_reason}",
            "/verification", db)
    
    else:
        raise HTTPException(status_code=400, detail="Invalid action. Use: approve, reject, partial_approve")
    
    await db.commit()
    
    return {
        "status": target.verification_status,
        "user_id": user_id,
        "action": body.action,
        "reviewed_at": now.isoformat()
    }


