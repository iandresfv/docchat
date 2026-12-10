from collections.abc import Callable, Sequence
from typing import Any

import anthropic
import httpx
import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import update

from docchat.db.models import Pdf, PdfStatus
from docchat.db.session import Database
from tests.conftest import FakeAnthropic

from .conftest import Account, SignUp

type MakePdf = Callable[[Sequence[str]], bytes]


@pytest.fixture
async def ana(sign_up: SignUp) -> Account:
    return await sign_up("ana@example.com")


@pytest.fixture
async def pdf_id(client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf) -> str:
    files = {
        "file": (
            "doc.pdf",
            make_pdf(["Ingestion retries three times.", "Chat is not queued."]),
            "application/pdf",
        )
    }
    response = await client.post("/api/v1/pdfs", files=files, headers=ana.headers)
    return str(response.json()["id"])  # the inline queue has made it ready


@pytest.fixture
async def conversation_id(client: httpx.AsyncClient, ana: Account, pdf_id: str) -> str:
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


async def test_a_question_gets_a_cited_answer_with_sources_usage_and_latency(
    client: httpx.AsyncClient, ana: Account, conversation_id: str
) -> None:
    response = await ask(client, ana, conversation_id, "  How many retries?  ")

    assert response.status_code == 201, response.text
    question, answer = response.json()["user_message"], response.json()["assistant_message"]
    assert (question["seq"], question["role"], question["content"]) == (
        1,
        "human",
        "How many retries?",
    )
    assert (answer["seq"], answer["role"]) == (2, "assistant")
    assert answer["content"] == "The document says so [p.1]."
    assert {source["page"] for source in answer["sources"]} <= {1, 2}
    assert set(answer["sources"][0]) == {"chunk_id", "page", "score", "snippet"}
    assert answer["usage"]["model"] == "claude-haiku-5-5"
    assert (answer["usage"]["input_tokens"], answer["usage"]["output_tokens"]) == (100, 20)
    assert answer["usage"]["cost_usd"] > 0
    assert answer["latency_ms"] >= 0 and answer["finish_reason"] == "end_turn"

    detail = await client.get(f"/api/v1/conversations/{conversation_id}", headers=ana.headers)
    assert [m["seq"] for m in detail.json()["messages"]] == [1, 2]
    assert detail.json()["message_count"] == 2


async def test_a_follow_up_is_condensed_with_the_history(
    client: httpx.AsyncClient, ana: Account, conversation_id: str, chat_model: FakeAnthropic
) -> None:
    await ask(client, ana, conversation_id, "Is chat queued?")
    chat_model.prompts.clear()

    response = await ask(client, ana, conversation_id, "And ingestion?")

    assert response.json()["assistant_message"]["seq"] == 4
    condense, generate = chat_model.prompts
    assert "User: Is chat queued?" in condense[-1].text
    assert generate[-1].text.endswith("Question: And ingestion?")
    # Condense and generate both count: two calls of 100 in and 20 out.
    assert response.json()["assistant_message"]["usage"]["input_tokens"] == 200


async def test_an_upstream_failure_is_a_503_and_leaves_no_trace(
    client: httpx.AsyncClient, ana: Account, conversation_id: str, chat_model: FakeAnthropic
) -> None:
    # The Anthropic SDK builds its requests with httpx2.
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    chat_model.fail_with = anthropic.APIConnectionError(request=request)

    response = await ask(client, ana, conversation_id, "Anyone there?")

    assert (response.status_code, slug(response)) == (503, "upstream-unavailable")
    assert response.json()["code"] == "model-unavailable"
    detail = await client.get(f"/api/v1/conversations/{conversation_id}", headers=ana.headers)
    assert detail.json()["messages"] == []  # retrying will not leave the question twice


async def test_the_content_must_be_one_to_four_thousand_characters(
    client: httpx.AsyncClient, ana: Account, conversation_id: str
) -> None:
    blank = await ask(client, ana, conversation_id, "   ")
    too_long = await ask(client, ana, conversation_id, "x" * 4001)

    assert blank.status_code == 422 and too_long.status_code == 422
    assert blank.json()["errors"][0]["loc"] == ["body", "content"]


async def test_a_pdf_being_reingested_answers_409(
    client: httpx.AsyncClient,
    ana: Account,
    conversation_id: str,
    pdf_id: str,
    database: Database,
) -> None:
    async with database.session() as session:
        await session.execute(update(Pdf).values(status=PdfStatus.PROCESSING))
        await session.commit()

    response = await ask(client, ana, conversation_id, "Still there?")

    assert (response.status_code, slug(response)) == (409, "pdf-not-ready")


async def test_questions_are_rate_limited_per_user(
    client: httpx.AsyncClient, ana: Account, conversation_id: str, app: FastAPI
) -> None:
    app.state.settings.rate_limit_messages_per_min = 2
    for n in range(2):
        assert (await ask(client, ana, conversation_id, f"q{n}")).status_code == 201

    response = await ask(client, ana, conversation_id, "one too many")

    assert (response.status_code, slug(response)) == (429, "rate-limited")
    assert "retry-after" in response.headers
    assert response.json()["code"] == "too-many-messages"


async def test_a_full_conversation_refuses_more_questions(
    client: httpx.AsyncClient, ana: Account, conversation_id: str, app: FastAPI
) -> None:
    app.state.settings.max_messages_per_conversation = 2
    assert (await ask(client, ana, conversation_id, "first")).status_code == 201

    response = await ask(client, ana, conversation_id, "second")

    assert (response.status_code, slug(response)) == (409, "conflict")
    assert "start a new one" in response.json()["detail"]
    assert (response.json()["code"], response.json()["params"]) == (
        "conversation-full",
        {"limit": 2},
    )


async def test_another_users_conversation_does_not_exist_for_them(
    client: httpx.AsyncClient, conversation_id: str, sign_up: SignUp
) -> None:
    bob = await sign_up("bob@example.com")

    response = await ask(client, bob, conversation_id, "Hello?")

    assert response.status_code == 404


async def test_deleting_a_conversation_gives_none_of_its_tokens_back(
    client: httpx.AsyncClient, ana: Account, pdf_id: str, conversation_id: str, app: FastAPI
) -> None:
    app.state.settings.user_daily_token_budget = 1
    assert (await ask(client, ana, conversation_id, "How many retries?")).status_code == 201
    used = (await client.get("/api/v1/usage/me", headers=ana.headers)).json()

    await client.delete(f"/api/v1/conversations/{conversation_id}", headers=ana.headers)
    fresh = await client.post(f"/api/v1/pdfs/{pdf_id}/conversations", json={}, headers=ana.headers)
    refused = await ask(client, ana, fresh.json()["id"], "And now?")

    assert (await client.get("/api/v1/usage/me", headers=ana.headers)).json() == used
    assert (refused.status_code, slug(refused)) == (429, "budget-exceeded")


async def test_deleting_the_pdf_leaves_what_it_cost_counted(
    client: httpx.AsyncClient, ana: Account, pdf_id: str, conversation_id: str
) -> None:
    await ask(client, ana, conversation_id, "How many retries?")
    used = (await client.get("/api/v1/usage/me", headers=ana.headers)).json()

    deleted = await client.delete(f"/api/v1/pdfs/{pdf_id}", headers=ana.headers)

    assert deleted.status_code == 204 and used["month"]["cost_usd"] > 0
    assert (await client.get("/api/v1/usage/me", headers=ana.headers)).json() == used


async def test_usage_me_sums_the_answers_of_the_caller_only(
    client: httpx.AsyncClient, ana: Account, conversation_id: str, sign_up: SignUp
) -> None:
    await ask(client, ana, conversation_id, "How many retries?")
    bob = await sign_up("bob@example.com")

    mine = (await client.get("/api/v1/usage/me", headers=ana.headers)).json()
    theirs = (await client.get("/api/v1/usage/me", headers=bob.headers)).json()

    assert (mine["today"]["tokens"], mine["today"]["messages"]) == (120, 1)
    assert mine["today"]["cost_usd"] > 0 and mine["month"] == mine["today"]
    assert mine["limits"] == {"daily_tokens": 300_000}
    assert theirs["today"] == {"tokens": 0, "cost_usd": 0, "messages": 0}
