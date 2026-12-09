import asyncio
import time
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request, Response

from docchat import __version__
from docchat.api.schemas.health import HealthResponse, ReadinessResponse

ReadinessCheck = Callable[[], Awaitable[bool]]
CHECK_TIMEOUT_SECONDS = 2.0
# /ready is public (the client's offline banner polls it): within this window every caller gets
# the last result, so a flood of requests reaches the dependencies once every few seconds.
READY_CACHE_SECONDS = 5.0


class ReadinessCache:
    """The last results of a set of checks, shared by concurrent callers: one runs them, the
    others wait for its answer."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = asyncio.Lock()
        self._checks: dict[str, ReadinessCheck] | None = None
        self._results: list[bool] = []
        self._at = 0.0

    async def results(self, checks: dict[str, ReadinessCheck]) -> list[bool]:
        async with self._lock:
            fresh = self._clock() - self._at < READY_CACHE_SECONDS
            if checks is not self._checks or not fresh:
                self._results = list(
                    await asyncio.gather(*(_passes(check) for check in checks.values()))
                )
                self._checks, self._at = checks, self._clock()
            return self._results


router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> HealthResponse:
    """Liveness: the process answers. Calls no dependency, so a slow database never restarts it."""
    return HealthResponse(status="ok", version=__version__)


@router.get("/ready", responses={503: {"model": ReadinessResponse}})
async def ready(request: Request, response: Response) -> ReadinessResponse:
    """Readiness: every dependency answers, so the pod may receive traffic. The answer may be
    a few seconds old."""
    checks: dict[str, ReadinessCheck] = request.app.state.readiness_checks
    cache: ReadinessCache = request.app.state.readiness_cache
    results = await cache.results(checks)
    if not all(results):
        response.status_code = 503
    return ReadinessResponse(
        status="ready" if all(results) else "not_ready",
        checks={name: "ok" if ok else "fail" for name, ok in zip(checks, results, strict=True)},
        version=__version__,
    )


async def _passes(check: ReadinessCheck) -> bool:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            return await check()
    except Exception:
        return False
