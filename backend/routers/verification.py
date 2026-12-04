# /app/backend/routers/verification.py
# Identity verification (KYC) — the user's side. Rules live in services/kyc.py.
#
#   GET  /api/verification/requirements?registered=true|false   fields for my profile (drives the web form)
#   POST /api/verification/submit                                submit for admin review
#   GET  /api/verification/status                                where my verification stands

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import get_current_user
from models import User
from services import kyc

router = APIRouter(tags=["Verification"])

RESUBMITTABLE = ("pending", "rejected", "changes_requested", None)


@router.get("/api/verification/requirements")
async def verification_requirements(
    registered: Optional[bool] = Query(None, description="Merchants & providers: registered with CAC?"),
    user: User = Depends(get_current_user),
):
    profile = kyc.profile_for(user, registered)
    role = user.active_role or user.intended_role or "merchant"
    return {
        "profile": profile,
        "profile_label": kyc.PROFILE_LABELS[profile],
        "required": profile != "personal",
        # Businesses and providers choose registered / not registered on the form
        "asks_registered": role in ("merchant", "provider"),
        "registered": profile in ("business_registered", "provider_registered"),
        "fields": kyc.requirements(profile),
        "on_file": kyc.submission_view(user, profile),
        "field_statuses": kyc.field_statuses(user, profile),
        "flagged_fields": kyc.flagged_fields_of(user),
        "approved_fields": kyc.approved_fields_of(user),
        "steps": kyc.progress_steps(user, profile),
        "verification_status": user.verification_status,
        "reject_reason": user.verification_reject_reason,
    }


class VerificationSubmit(BaseModel):
    registered: Optional[bool] = None
    owner_name: Optional[str] = Field(None, max_length=255)
    legal_first_name: Optional[str] = Field(None, max_length=100)
    legal_last_name: Optional[str] = Field(None, max_length=100)
    nin_number: Optional[str] = Field(None, max_length=20)
    nin_front: Optional[str] = Field(None, max_length=500)
    nin_back: Optional[str] = Field(None, max_length=500)
    selfie: Optional[str] = Field(None, max_length=500)
    cac_number: Optional[str] = Field(None, max_length=30)
    cac_doc: Optional[str] = Field(None, max_length=500)
    licence_number: Optional[str] = Field(None, max_length=40)
    licence_doc: Optional[str] = Field(None, max_length=500)
    vehicle_reg_doc: Optional[str] = Field(None, max_length=500)
    bvn: Optional[str] = Field(None, max_length=20)
    # Legacy field names (older clients) — mapped onto the new keys
    director_name: Optional[str] = Field(None, max_length=255)
    nin_doc_url: Optional[str] = Field(None, max_length=500)
    selfie_photo_url: Optional[str] = Field(None, max_length=500)
    selfie_liveness_passed: Optional[bool] = None


@router.post("/api/verification/submit")
async def submit_verification(body: VerificationSubmit, user: User = Depends(get_current_user),
                              db: AsyncSession = Depends(get_db)):
    """Submit identity documents for admin review (see GET /api/verification/requirements)."""
    profile = kyc.profile_for(user, body.registered)
    if profile == "personal":
        return {"status": user.verification_status, "message": "Personal senders don't need verification."}
    if user.verification_status == "verified":
        raise HTTPException(status_code=409, detail="You're already verified.")
    if user.verification_status == "under_review":
        raise HTTPException(status_code=409, detail="Your documents are already being reviewed.")
    if user.verification_status == "suspended":
        raise HTTPException(status_code=403, detail="Your account is suspended. Contact support.")

    data = body.model_dump(exclude_none=True)
    data.setdefault("owner_name", data.get("director_name"))
    data.setdefault("nin_front", data.get("nin_doc_url"))
    data.setdefault("selfie", data.get("selfie_photo_url"))

    # If the admin flagged specific fields to fix, make sure the user actually updated them
    prev_flagged = kyc.flagged_fields_of(user) if user.verification_status == "changes_requested" else {}
    valid_keys = {f["key"] for f in kyc.requirements(profile)}
    labels = {f["key"]: f["label"] for f in kyc.requirements(profile)}
    unfixed = [k for k in prev_flagged if k in valid_keys and data.get(k) in (None, "")]
    if unfixed:
        problems = [f"{labels.get(k, k)}: please update this flagged item ({prev_flagged[k]})" for k in unfixed]
        raise HTTPException(status_code=422, detail={
            "code": "verification_incomplete", "problems": problems,
            "message": "Please fix: " + "; ".join(problems),
        })

    problems = kyc.apply_submission(user, profile, data)
    if problems:
        await db.rollback()
        raise HTTPException(status_code=422, detail={
            "code": "verification_incomplete", "problems": problems,
            "message": "Please fix: " + "; ".join(problems),
        })

    now = datetime.now(timezone.utc)
    if body.registered is not None and profile != "driver" and profile != "managed_driver":
        user.business_registered = bool(body.registered)
    user.kyc_profile = profile
    if user.selfie_photo_url:
        user.selfie_verified_at = now
        user.selfie_liveness_passed = True     # captured with the in-app live camera
    prev_approved = kyc.approved_fields_of(user)
    user.verification_status = "under_review"
    user.verification_submitted_at = now
    user.verification_reject_reason = None
    # Preserve previously approved fields so the admin knows what was already checked
    user.kyc_checklist = {"_approved": prev_approved, "_flagged": {}} if prev_approved else None
    await db.commit()
    return {
        "status": "under_review",
        "profile": profile,
        "message": "Documents submitted for review. We'll notify you once a strapQ admin has checked them.",
        "submitted_at": now.isoformat(),
    }


@router.get("/api/verification/status")
async def get_verification_status(user: User = Depends(get_current_user)):
    profile = user.kyc_profile or kyc.profile_for(user)
    return {
        "verification_status": user.verification_status,
        "profile": profile,
        "profile_label": kyc.PROFILE_LABELS.get(profile, profile),
        "submitted_at": user.verification_submitted_at.isoformat() if user.verification_submitted_at else None,
        "reviewed_at": user.verification_reviewed_at.isoformat() if user.verification_reviewed_at else None,
        "reject_reason": user.verification_reject_reason,
        "can_submit": user.verification_status in RESUBMITTABLE and profile != "personal",
        "documents": kyc.submission_view(user, profile),
        "field_statuses": kyc.field_statuses(user, profile),
        "flagged_fields": kyc.flagged_fields_of(user),
        "approved_fields": kyc.approved_fields_of(user),
        "steps": kyc.progress_steps(user, profile),
    }
