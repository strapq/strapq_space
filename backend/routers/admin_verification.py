# /app/backend/routers/admin_verification.py
# strapQ admin review of identity verification (KYC).
#
#   GET  /api/admin/verifications?status_filter=under_review|changes_requested|rejected|verified|suspended|all
#   GET  /api/admin/verifications/{user_id}
#   POST /api/admin/verifications/{user_id}/review
#        {action: approve | reject | request_changes | suspend, reject_reason?, checklist?: {key: true}}
#
# Rules:
#   - approve: the user must have submitted (under_review) a COMPLETE file for their profile, and the
#     admin must tick every checklist item for that profile (name matches NIN, face matches ID, …)
#   - an admin can never review their own verification
#   - reject / request_changes / suspend need a reason the user will see
#   - every view and decision is written to the admin activity log

from datetime import datetime, timezone
from typing import Optional, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import require_admin, notify_user
from models import User
from services import kyc
from services.audit import record

router = APIRouter(tags=["Admin"])

STATUSES = ("under_review", "changes_requested", "rejected", "verified", "suspended", "pending")


def _iso(dt):
    return dt.isoformat() if dt else None


def _summary(u: User) -> dict:
    profile = u.kyc_profile or kyc.profile_for(u)
    return {
        "id": u.id, "full_name": u.full_name, "email": u.email, "phone": u.phone,
        "role": u.active_role, "driver_type": u.driver_type, "business_name": u.business_name,
        "profile": profile, "profile_label": kyc.PROFILE_LABELS.get(profile, profile),
        "verification_status": u.verification_status,
        "submitted_at": _iso(u.verification_submitted_at),
        "reviewed_at": _iso(u.verification_reviewed_at),
        "reject_reason": u.verification_reject_reason,
    }


def _detail(u: User) -> dict:
    profile = u.kyc_profile or kyc.profile_for(u)
    return {
        **_summary(u),
        "fields": kyc.admin_view(u, profile),
        "checklist": kyc.checklist(profile),
        "approved_checklist": u.kyc_checklist if (u.verification_status == "verified") else None,
        "flagged_fields": kyc.flagged_fields_of(u),
        "approved_fields": kyc.approved_fields_of(u),
        "account_name": u.full_name,
    }


@router.get("/api/admin/verifications")
async def admin_get_verification_queue(
    request: Request,
    status_filter: Optional[str] = Query("under_review"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Queue with every document (short-lived signed URLs) — each view is logged."""
    q = select(User)
    if status_filter == "all":
        q = q.where(User.verification_status.in_(STATUSES[:-1]))
    elif status_filter in STATUSES:
        q = q.where(User.verification_status == status_filter)
    else:
        raise HTTPException(status_code=422, detail=f"status_filter must be one of {list(STATUSES)} or 'all'")
    users = (await db.execute(q.order_by(User.verification_submitted_at.desc()).limit(200))).scalars().all()
    users = [u for u in users if (u.kyc_profile or kyc.profile_for(u)) != "personal"]
    record(db, admin, "kyc.view_queue", summary=f"Viewed KYC queue ({status_filter}, {len(users)} records)",
           meta={"filter": status_filter, "user_ids": [u.id for u in users][:200]}, request=request)
    await db.commit()
    return {"verifications": [_detail(u) for u in users], "count": len(users)}


@router.get("/api/admin/verifications/{user_id}")
async def admin_get_verification(user_id: str, request: Request, admin: User = Depends(require_admin),
                                 db: AsyncSession = Depends(get_db)):
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    record(db, admin, "kyc.view", target_type="user", target_id=target.id,
           summary=f"Viewed KYC documents of {target.email}", request=request)
    await db.commit()
    return _detail(target)


class VerificationReview(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|request_changes|partial_approve|suspend)$")
    reject_reason: Optional[str] = Field(None, max_length=2000)
    checklist: Optional[Dict[str, bool]] = None
    # Per-field partial rejection: {field_key: "reason to fix"} — keeps all other fields approved
    flagged_fields: Optional[Dict[str, str]] = None
    approved_fields: Optional[List[str]] = None


@router.post("/api/admin/verifications/{user_id}/review")
async def admin_review_verification(
    user_id: str,
    body: VerificationReview,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin.id:
        raise HTTPException(status_code=403, detail="You can't review your own verification — ask another admin.")

    profile = target.kyc_profile or kyc.profile_for(target)
    action = "request_changes" if body.action == "partial_approve" else body.action
    reason = (body.reject_reason or "").strip() or None
    now = datetime.now(timezone.utc)

    if action == "approve":
        if target.verification_status != "under_review":
            raise HTTPException(status_code=409, detail=f"Nothing to approve — status is '{target.verification_status}'.")
        # Re-check the file against today's rules (e.g. camera-only photos)
        problems = kyc.apply_submission(target, profile, {})
        if problems:
            raise HTTPException(status_code=409, detail={
                "code": "kyc_incomplete", "problems": problems,
                "message": "The submission is incomplete — request changes instead: " + "; ".join(problems)})
        required = [c["key"] for c in kyc.checklist(profile)]
        ticked = body.checklist or {}
        unticked = [k for k in required if ticked.get(k) is not True]
        if unticked:
            raise HTTPException(status_code=422, detail={
                "code": "checklist_incomplete", "unticked": unticked,
                "message": "Confirm every check before approving: " + "; ".join(kyc.CHECKS[k] for k in unticked)})
        target.verification_status = "verified"
        target.kyc_verified = True
        target.identity_verified = True
        if profile == "driver":
            target.driver_licence_verified = True
        target.selfie_verified = bool(target.selfie_photo_url)
        target.verification_reject_reason = None
        target.kyc_checklist = {**{k: True for k in required}, "_by": admin.id, "_at": now.isoformat()}
        title, msg, link = ("Verification approved ✅",
                            "Your identity has been verified. You now have full access.", "/dashboard")
    elif action in ("reject", "request_changes", "suspend"):
        # Clean per-field flags (valid keys for this profile only)
        profile_fields = {f["key"]: f for f in kyc.requirements(profile)}
        clean_flagged: Dict[str, str] = {}
        if action == "request_changes" and body.flagged_fields:
            for k, note in body.flagged_fields.items():
                if k in profile_fields:
                    clean_flagged[k] = (note or "").strip() or "Please update and resubmit this item."
        if not reason and clean_flagged:
            reason = "Please update: " + "; ".join(
                f"{profile_fields[k]['label']} ({n})" for k, n in clean_flagged.items()
            )
        if not reason:
            raise HTTPException(status_code=400, detail="Tell the user what's wrong (reason is required).")
        target.verification_status = {"reject": "rejected", "request_changes": "changes_requested",
                                      "suspend": "suspended"}[action]
        target.verification_reject_reason = reason
        if action == "request_changes" and clean_flagged:
            if body.approved_fields is not None:
                clean_approved = [k for k in body.approved_fields if k in profile_fields and k not in clean_flagged]
            else:
                # Every other provided field not flagged stays approved so the user doesn't re-upload it
                clean_approved = [
                    k for k in profile_fields
                    if k not in clean_flagged and getattr(target, kyc.COLUMNS[k][0], None) not in (None, "")
                ]
            target.kyc_checklist = {
                "_flagged": clean_flagged,
                "_approved": clean_approved,
                "_by": admin.id,
                "_at": now.isoformat(),
            }
        else:
            target.kyc_checklist = None
        if action == "suspend":
            target.kyc_verified = False
            target.identity_verified = False
        title, msg, link = {
            "reject": ("Verification not approved", f"{reason} Please submit again.", "/verification"),
            "request_changes": ("Please update your verification", f"{reason}", "/verification"),
            "suspend": ("Account suspended", f"{reason} Contact support if you think this is a mistake.", "/support"),
        }[action]
    else:  # pragma: no cover — pattern-validated
        raise HTTPException(status_code=400, detail="Invalid action")

    target.verification_reviewed_at = now
    target.verification_reviewed_by = admin.id
    record(db, admin, f"kyc.{action}", target_type="user", target_id=target.id,
           summary=f"{admin.email} → {action} for {target.email} ({profile})",
           meta={"reason": reason, "checklist": target.kyc_checklist, "profile": profile}, request=request)
    await db.commit()
    await notify_user(target.id, title, msg, link, db)
    return {"status": target.verification_status, "user_id": target.id, "action": action,
            "reviewed_at": now.isoformat()}
