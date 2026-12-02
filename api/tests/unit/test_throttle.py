import ipaddress

from fakeredis import FakeAsyncRedis

from docchat.core.rate_limit import TokenBucket
from docchat.core.throttle import client_ip

PROXY = [ipaddress.ip_network("10.0.0.0/8")]


def test_a_direct_client_is_its_peer_whatever_it_forwards() -> None:
    assert client_ip("203.0.113.9", ["1.2.3.4"], PROXY) == "203.0.113.9"


def test_behind_a_trusted_proxy_the_last_untrusted_hop_is_the_client() -> None:
    # The client prepended a fake address; the ingress appended the real one.
    assert client_ip("10.0.0.5", ["1.2.3.4", "198.51.100.7"], PROXY) == "198.51.100.7"
    assert client_ip("10.0.0.5", ["198.51.100.7", "10.0.0.6"], PROXY) == "198.51.100.7"
    assert client_ip("10.0.0.5", [], PROXY) == "10.0.0.5"


async def test_the_bucket_allows_a_burst_then_refills_at_its_rate() -> None:
    bucket = TokenBucket(FakeAsyncRedis(), per_minute=60, burst=3)

    waits = [await bucket.take("ana", now=1000.0) for _ in range(4)]

    assert waits[:3] == [0, 0, 0] and 0.99 <= waits[3] <= 1.0
    assert await bucket.take("bob", now=1000.0) == 0
    assert await bucket.take("ana", now=1001.0) == 0  # a second later: one token back
    assert await bucket.take("ana", now=1001.0) > 0


async def test_the_bucket_fails_open_without_redis() -> None:
    redis = FakeAsyncRedis(connected=False)
    assert await TokenBucket(redis, per_minute=1, burst=1).take("ana") == 0
