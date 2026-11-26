# /app/backend/routers/v1/webhooks.py
# strapQ Public API v1 — Webhook subscription management.

import secrets
from typing import Optional, List

from pydantic import BaseModel, HttpUrl
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import WebhookSubscription
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error

router = APIRouter(prefix="/v1", tags=["Webhooks"])

# Valid event types
VALID_EVENTS = {
    "shipment.created",
    "shipment.dispatched",   # offered to drivers
    "shipment.accepted",     # a driver accepted
    "shipment.matched",
    "shipment.picked_up",
    "shipment.in_transit",
    "shipment.delivered",
    "shipment.cancelled",
    "storage.booked",
    "storage.expired",
    "tracking.location_update",
    "iot.alert",
    "payment.received",
    # Carrier fleet-system (FMS) events — see services/fms.py
    "job.offered",
    "job.assigned",
    "job.cancelled",
    "job.completed",
}


class CreateWebhookRequest(BaseModel):
    url: str  # HTTPS endpoint
    events: List[str]
    description: Optional[str] = None


class UpdateWebhookRequest(BaseModel):
    url: Optional[str] = None
    events: Optional[List[str]] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


@router.post("/webhooks", summary="Create webhook subscription")
async def create_webhook(
    data: CreateWebhookRequest,
    auth: V1AuthContext = Depends(require_scopes("webhooks:manage")),
    db: AsyncSession = Depends(get_db),
):
    """
    Subscribe to events via webhook.

    strapQ will POST a JSON payload to your URL whenever a subscribed event fires.
    Each request includes an `X-StrapQ-Signature` header (HMAC-SHA256) so you can
    verify the payload is authentic.

    **Available events:**
    - `shipment.created` — New shipment created
    - `shipment.matched` — Carrier/driver assigned
    - `shipment.picked_up` — Driver and vendor confirmed the handover and item count
    - `shipment.in_transit` — Pickup verified, en route
    - `shipment.delivered` — Delivery confirmed
    - `shipment.cancelled` — Shipment cancelled
    - `storage.booked` — Storage booking confirmed
    - `storage.expired` — Storage booking ended
    - `tracking.location_update` — GPS ping (throttled to 1/min)
    - `iot.alert` — IoT threshold breached
    - `payment.received` — Wallet top-up confirmed
    """

    # Validate events
    invalid = [e for e in data.events if e not in VALID_EVENTS]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail=error(
                "VALIDATION_ERROR",
                f"Invalid event type(s): {', '.join(invalid)}",
                details={"valid_events": sorted(VALID_EVENTS)},
            ),
        )

    # Generate signing secret
    webhook_secret = f"whsec_{secrets.token_hex(32)}"

    sub = WebhookSubscription(
        user_id=auth.user_id,
        api_key_id=auth.api_key_id,
        url=data.url,
        secret=webhook_secret,
        events=data.events,
        description=data.description,
    )

    db.add(sub)
    await db.commit()
    await db.refresh(sub)

    return success({
        "id": sub.id,
        "url": sub.url,
        "events": sub.events,
        "secret": webhook_secret,  # Only shown once on creation
        "is_active": sub.is_active,
        "message": "Webhook created. Save the secret — it won't be shown again.",
    })


@router.get("/webhooks", summary="List webhook subscriptions")
async def list_webhooks(
    auth: V1AuthContext = Depends(require_scopes("webhooks:manage")),
    db: AsyncSession = Depends(get_db),
):
    """List all webhook subscriptions for your account."""

    result = await db.execute(
        select(WebhookSubscription)
        .where(WebhookSubscription.user_id == auth.user_id)
        .order_by(WebhookSubscription.created_at.desc())
    )
    subs = result.scalars().all()

    return success([{
        "id": s.id,
        "url": s.url,
        "events": s.events,
        "description": s.description,
        "is_active": s.is_active,
        "last_delivery_at": s.last_delivery_at.isoformat() if s.last_delivery_at else None,
        "last_status_code": s.last_status_code,
        "consecutive_failures": s.consecutive_failures,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    } for s in subs])


@router.delete("/webhooks/{webhook_id}", summary="Delete webhook subscription")
async def delete_webhook(
    webhook_id: str,
    auth: V1AuthContext = Depends(require_scopes("webhooks:manage")),
    db: AsyncSession = Depends(get_db),
):
    """Delete a webhook subscription."""

    result = await db.execute(
        select(WebhookSubscription).where(and_(
            WebhookSubscription.id == webhook_id,
            WebhookSubscription.user_id == auth.user_id,
        ))
    )
    sub = result.scalar_one_or_none()

    if not sub:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Webhook not found"))

    await db.delete(sub)
    await db.commit()

    return success({"deleted": True, "id": webhook_id})


@router.get("/webhooks/events", summary="List available events")
async def list_events(
    auth: V1AuthContext = Depends(require_scopes("webhooks:manage")),
):
    """List all subscribable webhook event types with descriptions."""

    event_docs = {
        "shipment.created": "Fired when a new shipment is created",
        "shipment.matched": "Fired when a carrier or driver is assigned",
        "shipment.picked_up": "Fired when driver and vendor confirm the pickup handover and item count",
        "shipment.in_transit": "Fired when pickup is verified and driver departs",
        "shipment.delivered": "Fired when delivery is confirmed",
        "shipment.cancelled": "Fired when a shipment is cancelled",
        "storage.booked": "Fired when a storage booking is confirmed",
        "storage.expired": "Fired when a storage booking period ends",
        "tracking.location_update": "GPS location ping (throttled to max 1/minute)",
        "iot.alert": "IoT sensor threshold breached (temperature, humidity, door)",
        "payment.received": "Wallet top-up confirmed via Paystack",
    }

    return success([
        {"event": event, "description": desc}
        for event, desc in sorted(event_docs.items())
    ])
