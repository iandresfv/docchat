"""Every API request passes a per-client token bucket before any route runs.

The client is the user when the request carries a valid access token, else its IP. The IP is
the connection's peer, or, when the peer is a trusted proxy (the ingress), the last address in
X-Forwarded-For that is not one: a client can prepend anything to that header, but not append.
"""

import ipaddress
import math
from collections.abc import Sequence

from starlette.types import ASGIApp, Receive, Scope, Send

from docchat.core.errors import ErrorCode, Unauthorized, problem_response
from docchat.core.rate_limit import TokenBucket
from docchat.core.security import decode_access_token
from docchat.core.settings import Settings
from docchat.observability.metrics import BUDGET_REJECTIONS_TOTAL

type Network = ipaddress.IPv4Network | ipaddress.IPv6Network

THROTTLED_PREFIX = "/api/"


class ThrottleMiddleware:
    def __init__(self, app: ASGIApp, *, bucket: TokenBucket, settings: Settings) -> None:
        self._app = app
        self._bucket = bucket
        self._settings = settings
        self._trusted = trusted_networks(settings)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith(THROTTLED_PREFIX):
            await self._app(scope, receive, send)
            return
        wait = await self._bucket.take(self.client_key(scope))
        if wait > 0:
            BUDGET_REJECTIONS_TOTAL.labels("requests").inc()
            retry_after = max(1, math.ceil(wait))
            response = problem_response(
                429,
                "rate-limited",
                f"Too many requests: try again in {retry_after} s.",
                instance=scope["path"],
                headers={"Retry-After": str(retry_after)},
                code=ErrorCode.TOO_MANY_REQUESTS,
                params={"retryAfter": retry_after},
            )
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def client_key(self, scope: Scope) -> str:
        headers = dict(scope["headers"])
        auth = headers.get(b"authorization", b"").decode("latin-1")
        scheme, _, token = auth.partition(" ")
        if scheme.lower() == "bearer" and token:
            try:
                return f"user:{decode_access_token(token, self._settings)}"
            except Unauthorized:
                pass  # limited by IP like any anonymous request; the route answers 401
        return f"ip:{scope_client_ip(scope, self._trusted)}"


def trusted_networks(settings: Settings) -> list[Network]:
    return [ipaddress.ip_network(net, strict=False) for net in settings.trusted_proxies]


def scope_client_ip(scope: Scope, trusted: Sequence[Network]) -> str:
    """The address a request is limited by: see `client_ip`."""
    headers = dict(scope["headers"])
    forwarded = headers.get(b"x-forwarded-for", b"").decode("latin-1")
    peer = scope["client"][0] if scope.get("client") else "unknown"
    return client_ip(peer, forwarded.split(","), trusted)


def client_ip(peer: str, forwarded: Sequence[str], trusted: Sequence[Network]) -> str:
    if not _within(peer, trusted):
        return peer
    for hop in reversed([part.strip() for part in forwarded if part.strip()]):
        if not _within(hop, trusted):
            return hop
    return peer


def _within(address: str, networks: Sequence[Network]) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in network for network in networks)
