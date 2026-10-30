# /app/backend/services/v1/idempotency.py
# Idempotency key handling for /v1/ POST endpoints.
#
# When a client sends X-Idempotency-Key header, we store the response
# and return the cached result if the same key is sent again.
# This prevents duplicate shipments/bookings from retries.
#
# Usage in a router:
#   from services.v1.idempotency import check_idempotency, save_idempotency
#
#   cached = await check_idempotency(db, auth.api_key_id, idempotency_key)
#   if cached:
#       return cached
#   ... do the work ...
#   await save_idempotency(db, auth.api_key_id, idempotency_key, response)
#   return response

import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import Column, String, Text, DateTime, select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import Base
from models import generate_uuid

logger = logging.getLogger("strapq.v1.idempotency")

# TTL for idempotency keys — 24 hours
IDEMPOTENCY_TTL = timedelta(hours=24)


class IdempotencyRecord(Base):
    """Stores response for idempotent POST requests."""
    __tablename__ = "idempotency_records"

    id          = Column(String(36), primary_key=True, default=generate_uuid)
    api_key_id  = Column(String(36), nullable=False, index=True)
    idempotency_key = Column(String(255), nullable=False)
    response_body   = Column(Text, nullable=False)  # JSON-serialised response
    created_at  = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


async def check_idempotency(
    db: AsyncSession,
    api_key_id: str,
    idempotency_key: Optional[str],
) -> Optional[dict]:
    """
    Check if an idempotency key has been used before.

    Returns the cached response dict if found and not expired, else None.
    """
    if not idempotency_key:
        return None

    result = await db.execute(
        select(IdempotencyRecord).where(and_(
            IdempotencyRecord.api_key_id == api_key_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
        ))
    )
    record = result.scalar_one_or_none()

    if not record:
        return None

    # Check TTL
    if record.created_at and (datetime.now(timezone.utc) - record.created_at.replace(tzinfo=timezone.utc)) > IDEMPOTENCY_TTL:
        # Expired — delete and return None
        await db.delete(record)
        await db.commit()
        return None

    try:
        return json.loads(record.response_body)
    except (json.JSONDecodeError, TypeError):
        return None


async def save_idempotency(
    db: AsyncSession,
    api_key_id: str,
    idempotency_key: Optional[str],
    response: dict,
) -> None:
    """
    Save a response against an idempotency key.

    Called after a successful POST operation.
    """
    if not idempotency_key:
        return

    record = IdempotencyRecord(
        api_key_id=api_key_id,
        idempotency_key=idempotency_key,
        response_body=json.dumps(response, default=str),
    )
    db.add(record)
    try:
        await db.commit()
    except Exception as exc:
        logger.warning(f"Failed to save idempotency key: {exc}")
