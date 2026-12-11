"""Redis-backed rate limiting and cache (fakeredis), plus fallback when Redis is down."""
import asyncio
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402
from services import redis_client, rate_limit, cache  # noqa: E402

fakeredis = pytest.importorskip("fakeredis")


def run(coro):
    return asyncio.run(coro)


def test_rate_limit_uses_redis_shared_window():
    async def go():
        r = fakeredis.FakeAsyncRedis(decode_responses=True)
        redis_client.set_client_for_tests(r)
        try:
            for _ in range(3):
                await rate_limit.acheck("t", "u:1", 3, 60)
            with pytest.raises(HTTPException) as e:
                await rate_limit.acheck("t", "u:1", 3, 60)
            assert e.value.status_code == 429 and int(e.value.headers["Retry-After"]) >= 1
            assert await r.zcard(redis_client.key("rl", "t", "u:1")) == 3    # rejected call not stored
            assert not rate_limit._hits                                       # memory fallback unused
            await rate_limit.acheck("t", "u:2", 3, 60)                        # other users unaffected
        finally:
            redis_client.set_client_for_tests(None)
    run(go())


class _Broken:
    def pipeline(self, *a, **k):
        raise ConnectionError("down")

    async def get(self, *a, **k):
        raise ConnectionError("down")

    async def set(self, *a, **k):
        raise ConnectionError("down")


def test_falls_back_to_memory_when_redis_fails():
    async def go():
        redis_client.set_client_for_tests(_Broken())
        try:
            for _ in range(2):
                await rate_limit.acheck("fb", "u:1", 2, 60)
            with pytest.raises(HTTPException):
                await rate_limit.acheck("fb", "u:1", 2, 60)
            await cache.set_json("x", {"a": 1}, 30)
            assert await cache.get_json("x") == {"a": 1}
        finally:
            redis_client.set_client_for_tests(None)
    run(go())


def test_cache_roundtrip_and_prefix_invalidation_in_redis():
    async def go():
        r = fakeredis.FakeAsyncRedis(decode_responses=True)
        redis_client.set_client_for_tests(r)
        try:
            await cache.set_json("dir:a", {"n": 1}, 60)
            await cache.set_json("dir:b", {"n": 2}, 60)
            await cache.set_json("biz:shop", {"n": 3}, 60)
            assert await cache.get_json("dir:a") == {"n": 1}
            assert 0 < await r.ttl(redis_client.key("c", "dir:a")) <= 60
            await cache.delete_prefix("dir:")
            assert await cache.get_json("dir:a") is None and await cache.get_json("dir:b") is None
            assert await cache.get_json("biz:shop") == {"n": 3}
        finally:
            redis_client.set_client_for_tests(None)
    run(go())
