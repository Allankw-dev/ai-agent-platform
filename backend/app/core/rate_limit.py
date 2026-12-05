"""A per-key request limit shared by every API process (Phase 6B).

A fixed one-minute window counted in Redis, using Redis's own clock so API servers with different
clocks agree. If Redis cannot be reached the request goes ahead and a warning is logged: this
protects the platform from a client that loops, it is not a security control (the keys, scopes and
quotas are enforced in the database), and refusing every API call because Redis blinked would
cost more than it protects.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import redis.asyncio as redis
import structlog

from app.core.config import get_settings

log = structlog.get_logger()

WINDOW_SECONDS = 60

# Count this request in the current window. Returns {count, seconds until the window ends}.
HIT = """
local t = redis.call('TIME')
local window = math.floor(t[1] / 60)
local key = KEYS[1] .. ':' .. window
local count = redis.call('INCR', key)
if count == 1 then redis.call('EXPIRE', key, 120) end
return {count, 60 - (t[1] % 60)}
"""


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int  # seconds until the window resets


class RateLimiter(Protocol):
    async def hit(self, name: str, limit: int) -> RateDecision: ...


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        self._client = redis.from_url(url)

    async def hit(self, name: str, limit: int) -> RateDecision:
        try:
            count, reset = await self._client.eval(HIT, 1, f"ratelimit:{name}")
        except Exception:  # Redis down or slow: fail open, see the module docstring.
            log.warning("rate_limit_unavailable", name=name)
            return RateDecision(True, limit, limit, WINDOW_SECONDS)
        count, reset = int(count), int(reset)
        return RateDecision(count <= limit, limit, max(limit - count, 0), reset)


@lru_cache
def _limiter() -> RedisRateLimiter:
    return RedisRateLimiter(get_settings().redis_url)


def get_rate_limiter() -> RateLimiter:
    """The shared limiter (a dependency, so tests can replace it)."""
    return _limiter()
