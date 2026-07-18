"""Fixed-window rate limiter over redis (INCR + EXPIRE)."""

from __future__ import annotations

import redis.asyncio as aioredis


class RateLimiter:
    def __init__(self, redis: aioredis.Redis, prefix: str = "ratelimit") -> None:
        self._redis = redis
        self._prefix = prefix

    async def allow(self, key: str, *, limit: int, window_s: int) -> bool:
        redis_key = f"{self._prefix}:{key}"
        count: int = await self._redis.incr(redis_key)
        if count == 1:
            await self._redis.expire(redis_key, window_s)
        return count <= limit
