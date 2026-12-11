# /app/backend/services/redis_client.py
# Optional shared Redis / Render Key Value connection (REDIS_URL — use Render's *Internal* URL).
#
# Everything that uses Redis must keep working without it: when REDIS_URL is unset, the package is
# missing or the server is unreachable, get_redis() returns None and callers fall back to their
# in-process implementation. After a failure we wait RETRY_AFTER_S before trying again so a dead
# Redis never adds latency to every request.

from __future__ import annotations

import logging
import os
import time
from typing import Optional

logger = logging.getLogger(__name__)

REDIS_URL = (os.environ.get("REDIS_URL") or "").strip()
KEY_PREFIX = (os.environ.get("REDIS_KEY_PREFIX") or "strapq:").strip()
RETRY_AFTER_S = 30
_TIMEOUT_S = float(os.environ.get("REDIS_TIMEOUT_SECONDS", "0.5"))

_client = None
_down_until = 0.0
_override = None          # tests inject a fakeredis client here


def key(*parts: str) -> str:
    return KEY_PREFIX + ":".join(str(p) for p in parts)


def set_client_for_tests(client) -> None:
    """Inject a client (e.g. fakeredis.aioredis.FakeRedis()) or None to restore normal behaviour."""
    global _override, _down_until
    _override = client
    _down_until = 0.0


def mark_down(err: Exception) -> None:
    """Callers report a failed command; Redis is skipped for RETRY_AFTER_S."""
    global _down_until
    if _override is not None:
        return
    _down_until = time.monotonic() + RETRY_AFTER_S
    logger.warning("Redis unavailable (%s) — using in-process fallback for %ss", err, RETRY_AFTER_S)


def get_redis():
    """Shared async client, or None when Redis isn't configured / is temporarily down."""
    global _client
    if _override is not None:
        return _override
    if not REDIS_URL or time.monotonic() < _down_until:
        return None
    if _client is None:
        try:
            import redis.asyncio as aioredis
        except ImportError:
            logger.warning("REDIS_URL is set but the 'redis' package is not installed")
            mark_down(ImportError("redis package missing"))
            return None
        _client = aioredis.from_url(
            REDIS_URL,
            decode_responses=True,
            socket_timeout=_TIMEOUT_S,
            socket_connect_timeout=_TIMEOUT_S,
            health_check_interval=30,
            retry_on_timeout=False,
        )
    return _client


async def ping() -> Optional[bool]:
    """True/False when configured, None when Redis isn't configured (used by /api/health)."""
    r = get_redis()
    if r is None:
        return None if not REDIS_URL else False
    try:
        return bool(await r.ping())
    except Exception as e:  # noqa: BLE001
        mark_down(e)
        return False


async def close() -> None:
    global _client
    if _client is not None:
        try:
            await _client.aclose()
        except Exception:  # noqa: BLE001
            pass
        _client = None
