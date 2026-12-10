import pytest
from fakeredis import FakeAsyncRedis
from redis.asyncio import Redis

from docchat.core.errors import ErrorCode, RateLimited
from docchat.core.rate_limit import RateLimiter

CODE = ErrorCode.TOO_MANY_ATTEMPTS


async def test_requests_over_the_limit_are_refused_with_retry_after(
    redis: FakeAsyncRedis,
) -> None:
    limiter = RateLimiter(redis)
    for _ in range(3):
        await limiter.hit("auth:1.2.3.4", limit=3, window_seconds=60, code=CODE)

    with pytest.raises(RateLimited) as refused:
        await limiter.hit("auth:1.2.3.4", limit=3, window_seconds=60, code=CODE)

    retry_after = int((refused.value.headers or {})["Retry-After"])
    assert 1 <= retry_after <= 60
    assert refused.value.code == CODE
    assert refused.value.params == {"retryAfter": retry_after}


async def test_each_key_has_its_own_count(redis: FakeAsyncRedis) -> None:
    limiter = RateLimiter(redis)
    await limiter.hit("auth:1.1.1.1", limit=1, window_seconds=60, code=CODE)

    await limiter.hit("auth:2.2.2.2", limit=1, window_seconds=60, code=CODE)


async def test_the_counter_expires_with_its_window(redis: FakeAsyncRedis) -> None:
    await RateLimiter(redis).hit("auth:1.2.3.4", limit=5, window_seconds=60, code=CODE)

    [key] = await redis.keys("ratelimit:auth:1.2.3.4:*")
    assert 0 < await redis.ttl(key) <= 60


async def test_an_unreachable_redis_lets_requests_through() -> None:
    unreachable = Redis.from_url("redis://127.0.0.1:9/0", socket_connect_timeout=0.2)
    limiter = RateLimiter(unreachable)

    for _ in range(5):
        await limiter.hit("auth:1.2.3.4", limit=1, window_seconds=60, code=CODE)
    await unreachable.aclose()
