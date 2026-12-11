# /app/backend/services/cache.py
# Tiny JSON cache for hot, read-mostly, non-personal responses (public business pages, directory
# pages). Redis when REDIS_URL is set (shared + survives restarts of the web process), otherwise a
# small in-process TTL dict. Cache failures never break a request — they just miss.
#
# Keep TTLs short and never cache anything containing PII meant for one user.

from __future__ import annotations

import json
import time
from typing import Any, Optional

from services import redis_client

_local: dict[str, tuple[float, str]] = {}
_LOCAL_MAX = 2_000


async def get_json(name: str) -> Optional[Any]:
    k = redis_client.key("c", name)
    r = redis_client.get_redis()
    if r is not None:
        try:
            raw = await r.get(k)
            return json.loads(raw) if raw else None
        except Exception as e:  # noqa: BLE001
            redis_client.mark_down(e)
    hit = _local.get(k)
    if hit and hit[0] > time.monotonic():
        return json.loads(hit[1])
    _local.pop(k, None)
    return None


async def set_json(name: str, value: Any, ttl_s: int) -> None:
    k = redis_client.key("c", name)
    raw = json.dumps(value, default=str)
    r = redis_client.get_redis()
    if r is not None:
        try:
            await r.set(k, raw, ex=ttl_s)
            return
        except Exception as e:  # noqa: BLE001
            redis_client.mark_down(e)
    if len(_local) >= _LOCAL_MAX:
        now = time.monotonic()
        for kk in [kk for kk, (exp, _) in list(_local.items()) if exp <= now] or list(_local)[:_LOCAL_MAX // 4]:
            _local.pop(kk, None)
    _local[k] = (time.monotonic() + ttl_s, raw)


async def delete_prefix(prefix: str) -> None:
    """Invalidate every cached entry whose name starts with `prefix`."""
    full = redis_client.key("c", prefix)
    r = redis_client.get_redis()
    if r is not None:
        try:
            batch = [k async for k in r.scan_iter(match=full + "*", count=200)]
            if batch:
                await r.delete(*batch)
        except Exception as e:  # noqa: BLE001
            redis_client.mark_down(e)
    for k in [k for k in list(_local) if k.startswith(full)]:
        _local.pop(k, None)


def clear_local() -> None:
    _local.clear()
