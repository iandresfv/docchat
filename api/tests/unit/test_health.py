import asyncio

import httpx
import pytest
from fastapi import FastAPI

from docchat import __version__
from docchat.api.routes import health


async def test_health_answers_without_calling_dependencies(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_ready_checks_every_dependency(app: FastAPI) -> None:
    assert set(app.state.readiness_checks) == {"postgres", "redis", "storage", "vector_index"}


async def test_ready_when_every_check_passes(app: FastAPI, client: httpx.AsyncClient) -> None:
    async def passes() -> bool:
        return True

    app.state.readiness_checks = {"postgres": passes, "redis": passes}
    response = await client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"postgres": "ok", "redis": "ok"},
        "version": __version__,
    }


async def test_ready_is_503_when_a_check_fails_raises_or_hangs(
    app: FastAPI, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "CHECK_TIMEOUT_SECONDS", 0.05)

    async def passes() -> bool:
        return True

    async def fails() -> bool:
        return False

    async def raises() -> bool:
        raise ConnectionError("redis is down")

    async def hangs() -> bool:
        await asyncio.sleep(60)
        return True

    app.state.readiness_checks = {"a": passes, "b": fails, "c": raises, "d": hangs}
    response = await client.get("/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["checks"] == {"a": "ok", "b": "fail", "c": "fail", "d": "fail"}


async def test_ready_answers_a_burst_from_one_round_of_checks(
    app: FastAPI, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    async def counts() -> bool:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        return True

    app.state.readiness_checks = {"postgres": counts}
    responses = await asyncio.gather(*(client.get("/ready") for _ in range(20)))
    assert [r.status_code for r in responses] == [200] * 20
    assert calls == 1

    monkeypatch.setattr(health, "READY_CACHE_SECONDS", 0)
    await client.get("/ready")
    assert calls == 2
