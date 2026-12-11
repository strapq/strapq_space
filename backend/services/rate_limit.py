# /app/backend/services/rate_limit.py
# Sliding-window rate limiter for the expensive / spammable endpoints
# (driver search, dispatch, offers, negotiation, directory / board browsing).
#
#   @router.post("/api/orders/match", dependencies=[Depends(rate_limit("match", 20, 60))])
#
# Keyed by the caller's user id (from the bearer token, no DB hit) or, without a token, the client
# IP. Over the limit -> 429 with Retry-After.
#
# Storage: Redis (REDIS_URL, Render Key Value internal URL) when available, so limits are shared by
# every instance/worker and survive a deploy of the web service. If Redis is not configured or is
# unreachable, it falls back to an in-process window automatically (never fails the request).
# RATE_LIMITS_ENABLED=false turns it off (e.g. load tests).

from __future__ import annotations

import os
import time
import uuid
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from services import redis_client

ENABLED = os.environ.get("RATE_LIMITS_ENABLED", "true").strip().lower() not in ("0", "false", "no")
_hits: dict[tuple[str, str], deque] = defaultdict(deque)
_MAX_KEYS = 50_000


def _identity(request: Request) -> str:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        try:
            import jwt
            from config import SECRET_KEY, ALGORITHM
            sub = jwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM]).get("sub")
            if sub:
                return f"u:{sub}"
        except Exception:
            pass        # invalid token: the endpoint's own auth rejects it; limit by IP meanwhile
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return f"ip:{fwd or (request.client.host if request.client else 'unknown')}"


def _too_many(retry: int) -> HTTPException:
    retry = max(1, int(retry))
    return HTTPException(
        status_code=429,
        detail=f"Too many requests - please wait {retry}s and try again.",
        headers={"Retry-After": str(retry)},
    )


def check(bucket: str, key: str, limit: int, window_s: int, now: float | None = None) -> None:
    """In-process sliding window (fallback, and what unit tests exercise directly)."""
    if not ENABLED:
        return
    now = time.monotonic() if now is None else now
    q = _hits[(bucket, key)]
    while q and now - q[0] >= window_s:
        q.popleft()
    if len(q) >= limit:
        raise _too_many(window_s - (now - q[0]) + 1)
    q.append(now)
    if len(_hits) > _MAX_KEYS:          # drop idle keys so memory stays bounded
        for k in [k for k, v in list(_hits.items()) if not v or now - v[-1] >= 3600]:
            _hits.pop(k, None)


async def _check_redis(r, bucket: str, key: str, limit: int, window_s: int) -> None:
    """Sliding log in a sorted set: one round trip for the common (allowed) case."""
    now = time.time()
    rkey = redis_client.key("rl", bucket, key)
    member = f"{now:.6f}:{uuid.uuid4().hex[:8]}"
    async with r.pipeline(transaction=True) as pipe:
        pipe.zremrangebyscore(rkey, 0, now - window_s)
        pipe.zcard(rkey)
        pipe.zadd(rkey, {member: now})
        pipe.expire(rkey, window_s + 1)
        _, count, _, _ = await pipe.execute()
    if count >= limit:
        await r.zrem(rkey, member)                 # rejected calls don't extend the window
        oldest = await r.zrange(rkey, 0, 0, withscores=True)
        retry = (oldest[0][1] + window_s - now + 1) if oldest else window_s
        raise _too_many(retry)


async def acheck(bucket: str, key: str, limit: int, window_s: int) -> None:
    if not ENABLED:
        return
    r = redis_client.get_redis()
    if r is not None:
        try:
            await _check_redis(r, bucket, key, limit, window_s)
            return
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001 - Redis hiccup: fall back, never 500
            redis_client.mark_down(e)
    check(bucket, key, limit, window_s)


def rate_limit(bucket: str, limit: int, window_s: int = 60):
    """FastAPI dependency: at most `limit` calls per `window_s` seconds per caller for `bucket`."""
    async def _dep(request: Request) -> None:
        await acheck(bucket, _identity(request), limit, window_s)
    return _dep


def reset() -> None:
    _hits.clear()
