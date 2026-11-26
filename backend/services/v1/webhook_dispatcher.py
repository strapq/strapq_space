# /app/backend/services/v1/webhook_dispatcher.py
# Outbound webhook delivery with HMAC-SHA256 signing, retries, and health tracking.
#
# Usage:
#   from services.v1.webhook_dispatcher import dispatch_event
#   await dispatch_event(db, user_id="...", event="shipment.delivered", data={...})

import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select, update, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models import WebhookSubscription, WebhookDeliveryLog

logger = logging.getLogger("strapq.v1.webhooks")

# Retry schedule: immediate, 30s, 2min, 10min, 1hr
RETRY_DELAYS = [0, 30, 120, 600, 3600]
MAX_CONSECUTIVE_FAILURES = 10


def _sign_payload(payload_bytes: bytes, secret: str) -> str:
    """HMAC-SHA256 signature for webhook payload verification."""
    return "sha256=" + hmac.new(
        secret.encode(),
        payload_bytes,
        hashlib.sha256,
    ).hexdigest()


async def dispatch_event(
    db: AsyncSession,
    *,
    user_id: str,
    event: str,
    data: dict,
) -> int:
    """
    Dispatch a webhook event to all matching subscriptions for a user.

    Returns the number of successful deliveries.

    This is called inline (not queued) for simplicity.
    For production scale, consider pushing to a background task queue.
    """

    # Find active subscriptions that listen for this event
    result = await db.execute(
        select(WebhookSubscription).where(and_(
            WebhookSubscription.user_id == user_id,
            WebhookSubscription.is_active == True,
        ))
    )
    subscriptions = result.scalars().all()

    if not subscriptions:
        return 0

    # Build the payload once
    payload = {
        "event": event,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "data": data,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), default=str).encode()

    delivered_count = 0

    for sub in subscriptions:
        # Check if this subscription listens for this event
        if event not in (sub.events or []):
            continue

        # Sign the payload
        signature = _sign_payload(payload_bytes, sub.secret)

        # Attempt delivery (single attempt inline, retries would be background)
        status_code = None
        response_body = None
        delivered = False

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    sub.url,
                    content=payload_bytes,
                    headers={
                        "Content-Type": "application/json",
                        "X-StrapQ-Signature": signature,
                        "X-StrapQ-Event": event,
                        "User-Agent": "strapQ-Webhooks/1.0",
                    },
                )
                status_code = resp.status_code
                response_body = resp.text[:1024]  # Store first 1KB
                delivered = 200 <= resp.status_code < 300

        except httpx.TimeoutException:
            status_code = 0
            response_body = "Connection timed out after 10s"
            logger.warning(f"Webhook timeout: {sub.url} for event {event}")

        except httpx.RequestError as exc:
            status_code = 0
            response_body = str(exc)[:1024]
            logger.warning(f"Webhook request error: {sub.url} — {exc}")

        except Exception as exc:
            status_code = 0
            response_body = str(exc)[:1024]
            logger.error(f"Webhook unexpected error: {sub.url} — {exc}")

        # Log the delivery attempt
        log = WebhookDeliveryLog(
            subscription_id=sub.id,
            event_type=event,
            payload=payload,
            status_code=status_code,
            response_body=response_body,
            attempt=1,
            delivered=delivered,
        )
        db.add(log)

        # Update subscription health
        now = datetime.now(timezone.utc)
        if delivered:
            sub.last_delivery_at = now
            sub.last_status_code = status_code
            sub.consecutive_failures = 0
            delivered_count += 1
        else:
            sub.last_status_code = status_code
            sub.consecutive_failures = (sub.consecutive_failures or 0) + 1

            # Auto-disable after too many failures
            if sub.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                sub.is_active = False
                logger.warning(
                    f"Webhook auto-disabled after {MAX_CONSECUTIVE_FAILURES} failures: "
                    f"sub={sub.id}, url={sub.url}"
                )

    try:
        await db.commit()
    except Exception as exc:
        logger.error(f"Failed to commit webhook logs: {exc}")

    return delivered_count


async def fire_shipment_event(
    db: AsyncSession,
    *,
    user_id: str,
    event: str,
    order,
    extra: dict = None,
):
    """
    Convenience wrapper for shipment-related webhook events.

    Builds a standard shipment payload and dispatches it.
    """
    data = {
        "shipment_id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
    }

    if order.delivery_fee:
        data["delivery_fee"] = order.delivery_fee
    if order.pickup_city:
        data["pickup_city"] = order.pickup_city
    if order.delivery_city:
        data["delivery_city"] = order.delivery_city
    # Correlation fields so integrators can map events back to their own orders
    for key, attr in (("external_order_id", "external_order_id"), ("store_id", "store_id"), ("metadata", "meta")):
        value = getattr(order, attr, None)
        if value:
            data[key] = value

    # Add any extra fields (metadata, timestamps, etc.)
    if extra:
        data.update(extra)

    return await dispatch_event(db, user_id=user_id, event=event, data=data)
