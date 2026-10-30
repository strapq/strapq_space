# /app/backend/routers/documents.py
# Auto-extracted from server.py — Documents endpoints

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


router = APIRouter(tags=['Documents'])

# ==================== VETTING & DOCUMENT UPLOAD ====================

VETTING_SCORE_WEIGHTS = {
    "proof_of_ownership":    20,
    "floor_plan":            10,
    "exterior_photo":         8,
    "interior_photo":         8,
    "safety_certificate":    15,
    "food_safety_cert":      12,
    "cold_chain_cert":       15,
    "nafdac_cert":           12,
    "fire_safety":           10,
    "pest_control":           8,
    "insurance_doc":         12,
    "video_walkthrough":     10,
}

async def recalculate_vetting_score(asset_id: str, db: AsyncSession) -> int:
    """Sum score weights of all approved documents for this asset. Cap at 100."""
    docs_result = await db.execute(
        select(AssetDocument).where(
            and_(AssetDocument.asset_id == asset_id, AssetDocument.status == "approved")
        )
    )
    approved = docs_result.scalars().all()
    score = sum(VETTING_SCORE_WEIGHTS.get(d.doc_type, d.score_weight or 5) for d in approved)
    score = min(score, 100)

    # Auto-update vetting_status based on score
    new_status = "unvetted"
    if score >= 70:
        new_status = "virtually_vetted"
    elif score >= 40:
        new_status = "virtually_vetted"  # Partial vetting — still shows on marketplace

    await db.execute(update(Asset).where(Asset.id == asset_id).values(
        vetting_score=score, vetting_status=new_status
    ))
    return score


@router.post("/api/assets/{asset_id}/documents")
async def upload_asset_document(
    asset_id: str,
    body: DocumentUploadRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Upload a vetting document for an asset. Asset must be owned by the current user."""
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    if not asset or asset.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Asset not found or not yours")

    if body.doc_type not in VETTING_SCORE_WEIGHTS:
        raise HTTPException(status_code=400, detail=f"Unknown document type '{body.doc_type}'. Valid types: {list(VETTING_SCORE_WEIGHTS.keys())}")

    doc = AssetDocument(
        asset_id=asset_id,
        uploaded_by=user.id,
        doc_type=body.doc_type,
        file_url=body.file_url,
        file_name=body.file_name,
        score_weight=VETTING_SCORE_WEIGHTS.get(body.doc_type, 10),
        status="pending",
        created_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    return {
        "id": doc.id,
        "doc_type": doc.doc_type,
        "file_name": doc.file_name,
        "status": doc.status,
        "score_weight": doc.score_weight,
        "message": "Document submitted for review. Vetting score will update once approved by admin."
    }


@router.get("/api/assets/{asset_id}/documents")
async def list_asset_documents(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all vetting documents for an owned asset."""
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    is_owner = asset and asset.owner_id == user.id
    is_admin = "admin" in (user.roles or [])
    if not is_owner and not is_admin:
        raise HTTPException(status_code=403, detail="Not authorised")

    docs_result = await db.execute(
        select(AssetDocument).where(AssetDocument.asset_id == asset_id).order_by(AssetDocument.created_at.desc())
    )
    docs = docs_result.scalars().all()
    return [{
        "id": d.id,
        "doc_type": d.doc_type,
        "file_url": d.file_url,
        "file_name": d.file_name,
        "status": d.status,
        "score_weight": d.score_weight,
        "reject_reason": d.reject_reason,
        "reviewed_at": d.reviewed_at.isoformat() if d.reviewed_at else None,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    } for d in docs]


@router.patch("/api/admin/documents/{doc_id}/review")
async def admin_review_document(
    doc_id: str,
    action: str = Query(..., description="approve | reject"),
    reason: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin: approve or reject a vetting document. Triggers score recalculation."""
    if "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Admin only")
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="action must be 'approve' or 'reject'")

    doc_result = await db.execute(select(AssetDocument).where(AssetDocument.id == doc_id))
    doc = doc_result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    new_status = "approved" if action == "approve" else "rejected"
    await db.execute(update(AssetDocument).where(AssetDocument.id == doc_id).values(
        status=new_status,
        reviewed_by=user.id,
        reviewed_at=datetime.now(timezone.utc),
        reject_reason=reason if action == "reject" else None,
    ))
    await db.commit()

    # Recalculate vetting score and update asset
    new_score = await recalculate_vetting_score(doc.asset_id, db)
    await db.commit()

    # Notify asset owner
    asset_result = await db.execute(select(Asset).where(Asset.id == doc.asset_id))
    asset = asset_result.scalar_one_or_none()
    if asset:
        await evaluate_trust_tier(asset.owner_id, db)
        msg = f"✅ Your document '{doc.doc_type}' was approved! Vetting score: {new_score}/100." if action == "approve" \
              else f"⚠️ Your document '{doc.doc_type}' was rejected. Reason: {reason or 'No reason given'}."
        await notify_user(asset.owner_id, "Document Reviewed", msg, f"/assets/{doc.asset_id}", db)

    return {"doc_id": doc_id, "status": new_status, "new_vetting_score": new_score}


