"""Redis-backed sliding-window rate limiter.

Keeps a sorted set of request timestamps per client identity, trims everything
older than the window, and counts what remains. This is accurate across
instances (the state lives in Redis), unlike a per-process counter.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import redis.asyncio as redis

from app.cache import get_redis
from app.config import get_settings


@dataclass
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int  # seconds until the oldest request leaves the window


async def check_rate_limit(
    identity: str,
    *,
    client: redis.Redis | None = None,
) -> RateLimitResult:
    settings = get_settings()
    limit = settings.rate_limit_requests
    window = settings.rate_limit_window_seconds

    if not settings.rate_limit_enabled:
        return RateLimitResult(allowed=True, limit=limit, remaining=limit, retry_after=0)

    client = client or get_redis()
    key = f"ratelimit:{identity}"
    now = time.time()
    window_start = now - window

    pipe = client.pipeline()
    pipe.zremrangebyscore(key, 0, window_start)
    pipe.zcard(key)
    results = await pipe.execute()
    current = int(results[1])

    if current >= limit:
        oldest = await client.zrange(key, 0, 0, withscores=True)
        retry_after = window
        if oldest:
            retry_after = max(1, int(oldest[0][1] + window - now))
        return RateLimitResult(
            allowed=False, limit=limit, remaining=0, retry_after=retry_after
        )

    # Record this request and refresh the key TTL.
    member = f"{now}:{uuid.uuid4().hex}"
    pipe = client.pipeline()
    pipe.zadd(key, {member: now})
    pipe.expire(key, window + 1)
    await pipe.execute()

    return RateLimitResult(
        allowed=True,
        limit=limit,
        remaining=max(0, limit - current - 1),
        retry_after=0,
    )
