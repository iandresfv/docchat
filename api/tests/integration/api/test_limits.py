"""The limits in front of the model: the per-client token bucket on every request,
the user's daily tokens and the deployment's monthly USD; and /metrics counting what passed."""

from collections.abc import Callable, Sequence
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from docchat.core.settings import Settings

from .conftest import Account, SignUp


@pytest.fixture
def settings(worker_settings: Settings) -> Settings:
    # Six requests in a burst, then one a second: room for each test's setup, not for a loop.
    return worker_settings.model_copy(
        update={"rate_limit_burst": 6, "rate_limit_requests_per_min": 60}
    )


@pytest.fixture
async def ana(sign_up: SignUp) -> Account:
    return await sign_up("ana@example.com")


@pytest.fixture
async def conversation_id(
    client: httpx.AsyncClient, ana: Account, make_pdf: Callable[[Sequence[str]], bytes]
) -> str:
    files = {"file": ("doc.pdf", make_pdf(["Ingestion retries three times."]), "application/pdf")}
    pdf_id = (await client.post("/api/v1/pdfs", files=files, headers=ana.headers)).json()["id"]
    response = await client.post(
        f"/api/v1/pdfs/{pdf_id}/conversations", json={}, headers=ana.headers
    )
    return str(response.json()["id"])


async def ask(
    client: httpx.AsyncClient, account: Account, conversation_id: str, content: str
) -> httpx.Response:
    return await client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": content},
        headers=account.headers,
    )


def slug(response: httpx.Response) -> str:
    body: dict[str, Any] = response.json()
    return str(body["type"]).rsplit("/", 1)[1]


async def test_the_bucket_refuses_a_burst_per_client_with_retry_after(
    client: httpx.AsyncClient, ana: Account, sign_up: SignUp
) -> None:
    statuses = [
        (await client.get("/api/v1/usage/me", headers=ana.headers)).status_code for _ in range(8)
    ]
    refused = await client.get("/api/v1/usage/me", headers=ana.headers)
    bob = await sign_up("bob@example.com")  # another IP-less client: the sign-up's own bucket

    assert 429 in statuses and (refused.status_code, slug(refused)) == (429, "rate-limited")
    assert refused.headers["content-type"] == "application/problem+json"
    assert int(refused.headers["retry-after"]) >= 1
    assert refused.json()["code"] == "too-many-requests"
    assert (await client.get("/api/v1/usage/me", headers=bob.headers)).status_code == 200
    assert (await client.get("/health")).status_code == 200  # outside /api: never limited


async def test_past_the_daily_token_budget_questions_wait_for_tomorrow(
    client: httpx.AsyncClient, ana: Account, conversation_id: str, app: FastAPI
) -> None:
    app.state.settings.user_daily_token_budget = 1
    assert (await ask(client, ana, conversation_id, "first")).status_code == 201

    response = await ask(client, ana, conversation_id, "second")

    assert (response.status_code, slug(response)) == (429, "budget-exceeded")
    assert 0 < int(response.headers["retry-after"]) <= 86_400
    assert (response.json()["code"], response.json()["params"]) == (
        "daily-tokens-spent",
        {"limit": 1},
    )


async def test_past_the_monthly_cap_nobody_asks(
    client: httpx.AsyncClient, ana: Account, conversation_id: str, app: FastAPI
) -> None:
    app.state.settings.global_monthly_usd_cap = 1e-9
    assert (await ask(client, ana, conversation_id, "first")).status_code == 201

    response = await ask(client, ana, conversation_id, "second")

    assert (response.status_code, slug(response)) == (429, "budget-exceeded")
    assert response.json()["code"] == "monthly-budget-spent"


async def test_metrics_count_requests_tokens_and_cost(
    client: httpx.AsyncClient, ana: Account, conversation_id: str
) -> None:
    assert (await ask(client, ana, conversation_id, "How many retries?")).status_code == 201

    body = (await client.get("/metrics")).text

    assert 'docchat_llm_tokens_total{kind="output",model="claude-haiku-5-5"}' in body
    assert "docchat_llm_cost_usd_total" in body
    assert 'docchat_llm_latency_seconds_count{model="claude-haiku-5-5",phase="generate"}' in body
    # The instrumentator's HTTP metrics, labelled by route template. (It registers them once
    # per process, so in tests they carry whichever test app came first.)
    assert "http_requests_total{" in body
