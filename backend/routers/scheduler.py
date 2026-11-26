# /app/backend/routers/scheduler.py
# Scheduler-callable maintenance endpoints (P1-4).
#
#   POST /api/scheduler/dispatch-cycle   header: X-Scheduler-Secret: <SCHEDULER_SECRET>
#
# Call it every minute from any cron (Cloud Scheduler, GitHub Actions, cron + curl).
# Disabled (503) until SCHEDULER_SECRET is set.

import hmac
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from config import (
    SCHEDULER_SECRET, OFFER_TTL_SECONDS, REDISPATCH_MAX_AGE_HOURS, DISPATCH_BATCH_LIMIT,
)
from services.dispatch_cycle import run_dispatch_cycle

router = APIRouter(tags=["Scheduler"])


def _check_secret(provided: Optional[str]) -> None:
    if not SCHEDULER_SECRET:
        raise HTTPException(status_code=503, detail="Scheduler endpoint disabled: SCHEDULER_SECRET is not set")
    if not provided or not hmac.compare_digest(provided.encode(), SCHEDULER_SECRET.encode()):
        raise HTTPException(status_code=401, detail="Invalid scheduler secret")


@router.post("/api/scheduler/dispatch-cycle")
async def dispatch_cycle(
    x_scheduler_secret: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """Expire stale driver offers and re-dispatch delivery orders still waiting for a driver."""
    _check_secret(x_scheduler_secret)
    return await run_dispatch_cycle(
        db,
        ttl_seconds=OFFER_TTL_SECONDS,
        max_age_hours=REDISPATCH_MAX_AGE_HOURS,
        batch_limit=DISPATCH_BATCH_LIMIT,
    )
