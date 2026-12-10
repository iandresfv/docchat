"""Rate limits in Redis: fixed windows for sign-ins, uploads and questions, and a
token bucket for every request."""

import math
import time

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from docchat.core.errors import ErrorCode, RateLimited

logger = structlog.get_logger("docchat.rate_limit")


class RateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, *, limit: int, window_seconds: int, code: ErrorCode) -> None:
        """Count one request against `key`; raise `RateLimited`, named by `code`, once `limit` is
        passed in the current window.

        Fails open: when Redis does not answer, the request goes through and the event is
        logged. Availability matters more than enforcement here.
        """
        now = time.time()
        window = int(now // window_seconds)
        redis_key = f"ratelimit:{key}:{window}"
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                # INCR and EXPIRE in one MULTI: the key never outlives its window.
                pipe.incr(redis_key)
                pipe.expire(redis_key, window_seconds)
                count, _ = await pipe.execute()
        except RedisError as exc:
            logger.warning("rate_limit.unavailable", key=key, error=str(exc))
            return
        if count > limit:
            retry_after = math.ceil((window + 1) * window_seconds - now)
            raise RateLimited(
                f"Too many attempts: try again in {retry_after} s.",
                retry_after=retry_after,
                code=code,
            )


# Refill by the time elapsed, take one token if there is one, and store the bucket, in one
# atomic step: two API replicas hitting the same bucket never both take its last token.
_TAKE = """
local rate, capacity, now = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local state = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(state[1]) or capacity
local ts = tonumber(state[2]) or now
tokens = math.min(capacity, tokens + math.max(0, now - ts) * rate)
local wait = 0
if tokens >= 1 then
  tokens = tokens - 1
else
  wait = (1 - tokens) / rate
end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', tostring(now))
redis.call('EXPIRE', KEYS[1], math.ceil(capacity / rate) + 1)
return tostring(wait)
"""


class TokenBucket:
    """The limiter for every request: `per_minute` a minute on average, bursts of up to
    `burst`. Unlike a fixed window, it never lets twice the limit through across a window's
    edge. Fails open, like `RateLimiter`."""

    def __init__(self, redis: Redis, *, per_minute: int, burst: int) -> None:
        self._redis = redis
        self._rate = per_minute / 60
        self._burst = burst

    async def take(self, key: str, *, now: float | None = None) -> float:
        """Seconds to wait before `key` may send again; 0 when this request may go."""
        now = time.time() if now is None else now
        try:
            wait = await self._redis.eval(_TAKE, 1, f"bucket:{key}", self._rate, self._burst, now)
        except RedisError as exc:
            logger.warning("rate_limit.unavailable", key=key, error=str(exc))
            return 0.0
        return float(wait)
