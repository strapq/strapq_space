# /app/backend/routers/admin_storage.py
# strapQ admin review of storage listings before they appear in the marketplace.
#
#   GET  /api/admin/storage-listings?status=pending_review|approved|rejected|suspended|all
#   POST /api/admin/storage-listings/{id}/review   {action: approve|reject|suspend|reinstate, notes}
#
# Approval requires: the owner's identity verified (KYC) and a complete listing
# (all required details + minimum photos). Owners are notified of every decision.

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import require_admin, notify_user
from models import Asset, User
from services import storage_billing as billing
from services.storage_service import resolve_url
from routers.storage_listings import APPROVED_VETTING, missing_fields, serialize_listing

logger = logging.getLogger("strapq")

router = APIRouter(tags=["Admin — Storage review"])

STATUS_FILTERS = {
    "pending_review": ("pending_review",),
    "approved": APPROVED_VETTING,
    "rejected": ("rejected",),
    "suspended": ("suspended",),
}


class ListingReview(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|suspend|reinstate)$")
    notes: Optional[str] = Field(None, max_length=2000)


def _admin_view(a: Asset, owner: Optional[User]) -> dict:
    d = serialize_listing(a, owner_view=True, owner=owner)
    d["photos"] = [resolve_url(p) for p in (a.photos or []) if p]
    d["owner"] = {
        "id": owner.id if owner else None,
        "name": (owner.business_name or owner.full_name) if owner else None,
        "email": owner.email if owner else None,
        "phone": owner.phone if owner else None,
        "verification_status": owner.verification_status if owner else None,
    } if owner else None
    d["vetting_status"] = a.vetting_status
    return d


@router.get("/api/admin/storage-listings")
async def list_for_review(
    status: str = Query("pending_review"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    q = select(Asset, User).join(User, User.id == Asset.owner_id).where(
        Asset.asset_type.in_(billing.STORAGE_TYPES), Asset.status != "archived")
    if status != "all":
        q = q.where(Asset.vetting_status.in_(STATUS_FILTERS.get(status, (status,))))
    rows = (await db.execute(q.order_by(Asset.updated_at.desc()))).all()
    counts = {}
    for key, values in STATUS_FILTERS.items():
        counts[key] = len((await db.execute(
            select(Asset.id).where(and_(Asset.asset_type.in_(billing.STORAGE_TYPES),
                                        Asset.status != "archived", Asset.vetting_status.in_(values)))
        )).all())
    return {"listings": [_admin_view(a, u) for a, u in rows], "counts": counts}


@router.post("/api/admin/storage-listings/{listing_id}/review")
async def review_listing(
    listing_id: str,
    body: ListingReview,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    a = await db.get(Asset, listing_id)
    if not a or a.asset_type not in billing.STORAGE_TYPES:
        raise HTTPException(status_code=404, detail="Listing not found")
    owner = await db.get(User, a.owner_id)
    notes = (body.notes or "").strip() or None

    if body.action == "approve":
        if not owner or owner.verification_status != "verified":
            raise HTTPException(status_code=409, detail="Verify the owner's identity (KYC) before approving their listing.")
        missing = missing_fields(a)
        if missing:
            raise HTTPException(status_code=409, detail="Listing is incomplete: " + ", ".join(missing))
        a.vetting_status = "virtually_vetted"
        title, msg = "Your space is live ✅", f"\"{a.name}\" was approved and is now visible to businesses on strapQ."
    elif body.action == "reject":
        if not notes:
            raise HTTPException(status_code=422, detail="Tell the owner what to fix (notes are required to reject).")
        a.vetting_status = "rejected"
        title, msg = "Your listing needs changes", f"\"{a.name}\": {notes}"
    elif body.action == "suspend":
        if not notes:
            raise HTTPException(status_code=422, detail="A reason is required to suspend a listing.")
        a.vetting_status = "suspended"
        title, msg = "Your listing was suspended", f"\"{a.name}\": {notes}"
    else:  # reinstate → back to the review queue
        a.vetting_status = "pending_review"
        title, msg = "Your listing is back under review", f"\"{a.name}\" will be reviewed again shortly."

    a.vetting_notes = notes
    a.vetting_reviewed_at = datetime.now(timezone.utc)
    a.vetting_reviewed_by = admin.id
    from services.audit import record
    record(db, admin, f"listing.{body.action}", target_type="listing", target_id=a.id,
           summary=f"{admin.email} → {body.action} storage listing \"{a.name}\"", meta={"notes": notes})
    await db.commit()
    logger.info(f"Storage listing {a.id} {body.action} by admin {admin.id}")
    try:
        await notify_user(a.owner_id, title, msg, "/storage/listings", db)
    except Exception as e:  # best-effort
        logger.warning(f"listing review notify failed: {e}")
    return {"id": a.id, "vetting_status": a.vetting_status, "notes": a.vetting_notes}
