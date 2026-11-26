# /app/backend/routers/fleet_integration.py
# "Connect your fleet system" settings for logistics companies (used by the /fleet page).
#
#   GET  /api/fleet-integration          mode, webhook health, keys, sync status
#   PUT  /api/fleet-integration          {dispatch_mode?, webhook_url?}
#   POST /api/fleet-integration/key      new API key with FMS scopes (raw key shown once)
#   POST /api/fleet-integration/test     send a sample job.offered to the webhook

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import get_current_user
from models import User, APIKey, WebhookSubscription, WebhookDeliveryLog
from services import fms

router = APIRouter(tags=["Fleet Integration"])

FMS_WEBHOOK_LABEL = "Fleet system"


async def _partners_or_404(db: AsyncSession, user: User):
    partners = await fms.company_partners(db, user.id)
    if not partners:
        raise HTTPException(status_code=404, detail="Create your carrier listing first")
    return partners


async def _fms_webhook(db: AsyncSession, user_id: str) -> WebhookSubscription | None:
    return (await db.execute(
        select(WebhookSubscription)
        .where(and_(WebhookSubscription.user_id == user_id, WebhookSubscription.description == FMS_WEBHOOK_LABEL))
        .order_by(WebhookSubscription.created_at.desc())
    )).scalars().first()


def _valid_url(url: str) -> bool:
    u = url.lower()
    if u.startswith("https://"):
        return True
    # plain http only for local development
    return u.startswith(("http://localhost", "http://127.0.0.1"))


@router.get("/api/fleet-integration")
async def get_integration(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    partners = await _partners_or_404(db, user)
    hook = await _fms_webhook(db, user.id)
    logs = []
    if hook:
        logs = (await db.execute(
            select(WebhookDeliveryLog).where(WebhookDeliveryLog.subscription_id == hook.id)
            .order_by(WebhookDeliveryLog.created_at.desc()).limit(5)
        )).scalars().all()
    keys = (await db.execute(
        select(APIKey).where(and_(APIKey.user_id == user.id, APIKey.platform == "fms", APIKey.is_active == True))  # noqa: E712
        .order_by(APIKey.created_at.desc())
    )).scalars().all()
    drivers = (await db.execute(
        select(func.count(User.id), func.count(User.external_id), func.max(User.last_location_at))
        .where(User.company_id == user.id)
    )).one()
    fms_only = (await db.execute(
        select(func.count(User.id)).where(and_(User.company_id == user.id, User.fms_only == True))  # noqa: E712
    )).scalar() or 0
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {
        "dispatch_mode": fms.mode_of(partners[0]),
        "modes": list(fms.DISPATCH_MODES),
        "partners": [{"id": p.id, "name": p.business_name, "dispatch_mode": fms.mode_of(p)} for p in partners],
        "webhook": {
            "id": hook.id, "url": hook.url, "events": hook.events or [], "is_active": bool(hook.is_active),
            "last_status_code": hook.last_status_code, "last_delivery_at": iso(hook.last_delivery_at),
            "consecutive_failures": hook.consecutive_failures or 0,
        } if hook else None,
        "recent_deliveries": [{
            "event": lg.event_type, "status_code": lg.status_code, "delivered": bool(lg.delivered),
            "at": iso(lg.created_at),
        } for lg in logs],
        "api_keys": [{"id": k.id, "name": k.name, "last_used_at": iso(k.last_used_at),
                      "created_at": iso(k.created_at)} for k in keys],
        "sync": {"drivers": drivers[0] or 0, "linked": drivers[1] or 0, "fms_only": fms_only,
                 "last_location_at": iso(drivers[2])},
    }


class IntegrationUpdate(BaseModel):
    dispatch_mode: Optional[str] = None
    webhook_url: Optional[str] = Field(None, max_length=500)


@router.put("/api/fleet-integration")
async def update_integration(data: IntegrationUpdate, user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)):
    partners = await _partners_or_404(db, user)
    out = {}
    if data.dispatch_mode is not None:
        if data.dispatch_mode not in fms.DISPATCH_MODES:
            raise HTTPException(status_code=422, detail=f"dispatch_mode must be one of: {', '.join(fms.DISPATCH_MODES)}")
        for p in partners:
            p.dispatch_mode = data.dispatch_mode
    if data.webhook_url is not None:
        url = data.webhook_url.strip()
        hook = await _fms_webhook(db, user.id)
        if not url:
            if hook:
                hook.is_active = False
        else:
            if not _valid_url(url):
                raise HTTPException(status_code=422, detail="Webhook URL must start with https://")
            if hook:
                hook.url, hook.is_active, hook.consecutive_failures = url, True, 0
                hook.events = sorted(set(hook.events or []) | set(fms.JOB_EVENTS))
            else:
                secret = f"whsec_{secrets.token_hex(32)}"
                db.add(WebhookSubscription(user_id=user.id, url=url, secret=secret,
                                           events=list(fms.JOB_EVENTS), description=FMS_WEBHOOK_LABEL))
                out["webhook_secret"] = secret          # shown once
    await db.commit()
    return {**(await get_integration(user=user, db=db)), **out}


class KeyCreate(BaseModel):
    name: str = Field("Fleet system", max_length=100)


@router.post("/api/fleet-integration/key")
async def create_fms_key(data: KeyCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _partners_or_404(db, user)
    raw = f"stpq_{secrets.token_hex(24)}"
    digest = hashlib.sha256(raw.encode()).hexdigest()
    key = APIKey(
        user_id=user.id, name=data.name or "Fleet system", platform="fms",
        key=f"h_{digest[:40]}",          # only the hash is stored; the raw key is never kept
        key_hash=digest, scopes=list(fms.FMS_SCOPES), rate_limit_rpm=300,
    )
    db.add(key)
    await db.commit()
    return {"id": key.id, "key": raw, "scopes": key.scopes,
            "message": "Copy this key now — it won't be shown again."}


@router.delete("/api/fleet-integration/key/{key_id}")
async def revoke_fms_key(key_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    key = (await db.execute(
        select(APIKey).where(and_(APIKey.id == key_id, APIKey.user_id == user.id, APIKey.platform == "fms"))
    )).scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="Key not found")
    key.is_active = False
    await db.commit()
    return {"message": "Key revoked"}


@router.post("/api/fleet-integration/test")
async def send_test_job(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    partners = await _partners_or_404(db, user)
    hook = await _fms_webhook(db, user.id)
    if not hook or not hook.is_active:
        raise HTTPException(status_code=409, detail="Add your webhook URL first")
    from services.v1.webhook_dispatcher import dispatch_event
    now = datetime.now(timezone.utc).isoformat()
    sample = {
        "test": True, "job_id": "test_" + secrets.token_hex(4), "tracking_code": "SQ-TEST",
        "status": "dispatched", "partner_id": partners[0].id, "partner_name": partners[0].business_name,
        "pickup": {"address": "12 Allen Avenue", "city": "Ikeja", "state": "Lagos", "lat": 6.6018, "lng": 3.3515},
        "dropoff": {"address": "1 Admiralty Way", "city": "Lekki", "state": "Lagos", "lat": 6.4474, "lng": 3.4723},
        "delivery_fee": 3500.0, "is_instant": True, "items": [{"name": "Sample parcel", "quantity": 1}],
        "offered_at": now, "driver": None,
    }
    delivered = await dispatch_event(db, user_id=user.id, event="job.offered", data=sample)
    await db.refresh(hook)
    return {"delivered": delivered > 0, "status_code": hook.last_status_code}
