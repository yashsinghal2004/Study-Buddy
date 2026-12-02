"""Rate limiting. In-process by default; Redis-backed so limits hold across replicas (HPA)."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from typing import Any, Protocol

log = logging.getLogger(__name__)


class RateLimiter(Protocol):
    async def allow(self, key: str) -> bool: ...


class InMemoryRateLimiter:
    """Sliding window per key. Correct for one process only."""

    def __init__(self, limit_per_minute: int) -> None:
        self._limit = limit_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def allow(self, key: str) -> bool:
        window, now = self._hits[key], time.monotonic()
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self._limit:
            return False
        window.append(now)
        return True


class RedisRateLimiter:
    """Fixed one-minute window shared by every replica (INCR + EXPIRE, atomic enough here).

    Fails *open* if Redis is unreachable: an outage of the limiter must not become an outage of
    the product. The failure is logged so it is visible.
    """

    def __init__(self, client: Any, limit_per_minute: int, prefix: str = "sb:rl") -> None:
        self._r = client
        self._limit = limit_per_minute
        self._prefix = prefix

    async def allow(self, key: str) -> bool:
        bucket = f"{self._prefix}:{key}:{int(time.time() // 60)}"
        try:
            count = await self._r.incr(bucket)
            if count == 1:
                await self._r.expire(bucket, 70)
        except Exception:
            log.exception("redis rate limiter unavailable; allowing request")
            return True
        return bool(count <= self._limit)


def build_rate_limiter(redis_url: str | None, limit_per_minute: int) -> RateLimiter:
    if not redis_url:
        return InMemoryRateLimiter(limit_per_minute)
    try:
        import redis.asyncio as redis
    except ImportError:
        log.warning("REDIS_URL is set but redis is not installed; using in-process limiter")
        return InMemoryRateLimiter(limit_per_minute)
    return RedisRateLimiter(redis.from_url(redis_url), limit_per_minute)
