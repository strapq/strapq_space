# /app/backend/services/v1/auth.py
# API key authentication with scopes and rate limiting for the /v1/ public API.
#
# Usage in a router:
#   from services.v1.auth import require_scopes, V1AuthContext
#
#   @router.post("/v1/shipments")
#   async def create_shipment(
#       auth: V1AuthContext = Depends(require_scopes("shipments:write")),
#       db: AsyncSession = Depends(get_db),
#   ):
#       # auth.user_id, auth.api_key_id, auth.scopes are available
#       ...

import hashlib
import logging
import time
from dataclasses import dataclass, field
from typing import Optional

from fastapi import Header, Depends, HTTPException, Request
from sqlalchemy import select, update, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import APIKey, User
from services.v1.envelope import error as err_envelope

logger = logging.getLogger("strapq.v1")

# ── In-memory sliding-window rate limiter ──
# Production: replace with Redis. This is sufficient for single-process dev.
_rate_windows: dict[str, list[float]] = {}
DEFAULT_RPM = 60


@dataclass
class V1AuthContext:
    """Injected into every /v1/ endpoint as the auth dependency."""
    user_id: str
    api_key_id: str
    scopes: list[str] = field(default_factory=list)
    environment: str = "live"          # "live" or "test"
    rate_limit_rpm: int = DEFAULT_RPM


def _hash_key(raw_key: str) -> str:
    """SHA-256 hash of the raw API key for DB lookup."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def _check_rate_limit(key_id: str, rpm: int) -> bool:
    """
    Sliding-window rate limiter.  Returns True if request is allowed.
    Evicts timestamps older than 60 s on every call.
    """
    now = time.time()
    window = _rate_windows.setdefault(key_id, [])
    # Evict old entries
    cutoff = now - 60
    _rate_windows[key_id] = [t for t in window if t > cutoff]
    window = _rate_windows[key_id]

    if len(window) >= rpm:
        return False  # rate limited

    window.append(now)
    return True


def require_scopes(*required_scopes: str):
    """
    FastAPI dependency factory.

    Usage:
        auth: V1AuthContext = Depends(require_scopes("shipments:write"))
    """

    async def _dependency(
        request: Request,
        x_api_key: str = Header(..., alias="X-API-Key"),
        x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
        db: AsyncSession = Depends(get_db),
    ) -> V1AuthContext:

        # stpq_ = current keys; stq_ = keys created by the dashboard before Nov 2026
        if not x_api_key or not x_api_key.startswith(("stpq_", "stq_")):
            raise HTTPException(
                status_code=401,
                detail=err_envelope("INVALID_API_KEY", "API key must start with 'stpq_'"),
            )

        # Look up API key — support both hashed (v1 keys) and raw (legacy keys)
        key_hash = _hash_key(x_api_key)
        result = await db.execute(
            select(APIKey).where(
                and_(
                    APIKey.is_active == True,
                    # Try hash first, fall back to raw key for backward compat
                    (APIKey.key_hash == key_hash) | (APIKey.key == x_api_key),
                )
            )
        )
        api_key = result.scalar_one_or_none()

        if not api_key:
            raise HTTPException(
                status_code=401,
                detail=err_envelope("INVALID_API_KEY", "API key not found or deactivated"),
            )

        # ── Scope check ──
        granted_scopes = api_key.scopes or []
        # "all" scope grants everything (for backward compat with legacy keys)
        if "all" not in granted_scopes:
            missing = [s for s in required_scopes if s not in granted_scopes]
            if missing:
                raise HTTPException(
                    status_code=403,
                    detail=err_envelope(
                        "INSUFFICIENT_SCOPE",
                        f"This API key lacks the required scope(s): {', '.join(missing)}",
                        details={"required": list(required_scopes), "granted": granted_scopes},
                    ),
                )

        # ── Rate limit ──
        rpm = api_key.rate_limit_rpm or DEFAULT_RPM
        if not _check_rate_limit(api_key.id, rpm):
            raise HTTPException(
                status_code=429,
                detail=err_envelope(
                    "RATE_LIMITED",
                    f"Rate limit exceeded ({rpm} requests/minute). Retry after a few seconds.",
                ),
            )

        # ── Update last_used_at counter ──
        try:
            from datetime import datetime, timezone
            await db.execute(
                update(APIKey)
                .where(APIKey.id == api_key.id)
                .values(
                    last_used_at=datetime.now(timezone.utc),
                    total_requests=(api_key.total_requests or 0) + 1,
                )
            )
            await db.commit()
        except Exception:
            pass  # Non-critical — don't fail the request

        return V1AuthContext(
            user_id=api_key.user_id,
            api_key_id=api_key.id,
            scopes=granted_scopes,
            environment=api_key.environment or "live",
            rate_limit_rpm=rpm,
        )

    return _dependency
