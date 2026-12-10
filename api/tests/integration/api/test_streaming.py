"""The SSE endpoint: the event contract, errors before and after the stream starts, and a
client that goes away mid-answer."""

import asyncio
import json
import uuid
from collections.abc import Callable, Sequence
from typing import Any

import anthropic
import httpx
import httpx2
import pytest
from fastapi import FastAPI
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import select

from docchat.api.deps import get_budget_service, get_chat_service
from docchat.api.schemas.common import Problem
from docchat.api.schemas.conversations import MessageOut
from docchat.core.security import decode_access_token
from docchat.db.models import Message
from docchat.db.session import Database
from tests.conftest import FakeAnthropic

from .conftest import Account, SignUp

type MakePdf = Callable[[Sequence[str]], bytes]
ANSWER = "Ingestion is retried three times with backoff [p.1]."


class MessageStart(BaseModel):
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    seq: int


class SourceOut(BaseModel):
    chunk_id: str
    page: int
    score: float
    snippet: str


class Delta(BaseModel):
    text: str


class UsageOut(BaseModel):
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    cost_usd: float


class MessageEnd(BaseModel):
    assistant_message: MessageOut


# The contract: one schema per event type.
SCHEMAS: dict[str, TypeAdapter[Any]] = {
    "message_start": TypeAdapter(MessageStart),
    "sources": TypeAdapter(list[SourceOut]),
    "delta": TypeAdapter(Delta),
    "usage": TypeAdapter(UsageOut),
    "message_end": TypeAdapter(MessageEnd),
    "error": TypeAdapter(Problem),
}


def parse_events(body: str) -> list[tuple[int, str, Any]]:
    """`(id, event, data)` for every event in an SSE body; comments (pings) are skipped."""
    events = []
    for frame in body.replace("\r\n", "\n").split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in frame.splitlines() if line and not line.startswith(":")
        )
        if "event" in fields:
            events.append((int(fields["id"]), fields["event"], json.loads(fields["data"])))
    return events


@pytest.fixture
async def ana(sign_up: SignUp) -> Account:
    return await sign_up("ana@example.com")


@pytest.fixture
async def conversation_id(client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf) -> str:
    content = make_pdf(["Ingestion retries three times.", "Chat is not queued."])
    files = {"file": ("doc.pdf", content, "application/pdf")}
    pdf_id = (await client.post("/api/v1/pdfs", files=files, headers=ana.headers)).json()["id"]
    response = await client.post(
        f"/api/v1/pdfs/{pdf_id}/conversations", json={}, headers=ana.headers
    )
    return str(response.json()["id"])


async def stream(
    client: httpx.AsyncClient, account: Account, conversation_id: str, content: str
) -> httpx.Response:
    return await client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={"content": content},
        headers={**account.headers, "Accept": "text/event-stream"},
    )


async def stored(database: Database, conversation_id: str) -> list[Message]:
    async with database.session() as session:
        rows = await session.scalars(
            select(Message)
            .where(Message.conversation_id == uuid.UUID(conversation_id))
            .order_by(Message.seq)
        )
        return list(rows)


async def test_a_streamed_answer_follows_the_event_contract_and_is_stored(
    client: httpx.AsyncClient,
    ana: Account,
    conversation_id: str,
    chat_model: FakeAnthropic,
    database: Database,
) -> None:
    chat_model.answer = ANSWER

    response = await stream(client, ana, conversation_id, "How many retries?")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_events(response.text)
    names = [name for _, name, _ in events]
    assert names[:2] == ["message_start", "sources"]
    assert names[-2:] == ["usage", "message_end"]
    assert set(names[2:-2]) == {"delta"}
    assert [event_id for event_id, _, _ in events] == list(range(1, len(events) + 1))
    for _, name, data in events:
        SCHEMAS[name].validate_python(data)  # raises on a payload that breaks the contract

    start = events[0][2]
    text = "".join(data["text"] for _, name, data in events if name == "delta")
    end = events[-1][2]["assistant_message"]
    assert text == ANSWER
    assert (end["id"], end["seq"], end["content"]) == (start["assistant_message_id"], 2, ANSWER)
    assert end["finish_reason"] == "end_turn" and end["usage"]["output_tokens"] == 20
    question, answer = await stored(database, conversation_id)
    assert (str(question.id), answer.content) == (start["user_message_id"], ANSWER)


async def test_failures_before_the_stream_are_ordinary_problems(
    client: httpx.AsyncClient, conversation_id: str, sign_up: SignUp
) -> None:
    bob = await sign_up("bob@example.com")

    response = await stream(client, bob, conversation_id, "Hello?")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"


async def test_an_upstream_failure_before_any_token_sends_an_error_and_keeps_nothing(
    client: httpx.AsyncClient,
    ana: Account,
    conversation_id: str,
    chat_model: FakeAnthropic,
    database: Database,
) -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    chat_model.fail_with = anthropic.APIConnectionError(request=request)

    events = parse_events((await stream(client, ana, conversation_id, "Hello?")).text)

    assert [name for _, name, _ in events] == ["message_start", "sources", "error"]
    assert events[-1][2]["status"] == 503
    assert events[-1][2]["type"].endswith("/upstream-unavailable")
    assert events[-1][2]["code"] == "model-unavailable"
    assert await stored(database, conversation_id) == []


async def test_a_failure_mid_answer_keeps_the_partial_text(
    client: httpx.AsyncClient,
    ana: Account,
    conversation_id: str,
    chat_model: FakeAnthropic,
    database: Database,
) -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    chat_model.answer = ANSWER
    chat_model.fail_with = anthropic.APIConnectionError(request=request)
    chat_model.fail_after_tokens = 3

    events = parse_events((await stream(client, ana, conversation_id, "Hello?")).text)

    deltas = [data["text"] for _, name, data in events if name == "delta"]
    assert len(deltas) == 3 and events[-1][1] == "error"
    _, answer = await stored(database, conversation_id)
    assert (answer.content, answer.finish_reason) == ("".join(deltas), "error")


async def test_a_client_that_goes_away_leaves_the_partial_answer(
    client: httpx.AsyncClient,
    ana: Account,
    conversation_id: str,
    chat_model: FakeAnthropic,
    database: Database,
    app: FastAPI,
) -> None:
    # httpx's in-process transport reads a response whole, so the disconnect is played at the
    # level the endpoint uses: the stream task is cancelled while tokens are still arriving.
    chat_model.answer = ANSWER
    chat_model.token_delay = 0.05
    resources, settings = app.state.resources, app.state.settings
    user_id = decode_access_token(ana.access_token, settings)
    received: list[tuple[str, Any]] = []
    three_deltas = asyncio.Event()

    async def emit(event: str, data: Any) -> None:
        received.append((event, data))
        if sum(name == "delta" for name, _ in received) == 3:
            three_deltas.set()

    async with resources.database.session() as session:
        budget = get_budget_service(session, resources, settings)
        chat = get_chat_service(session, resources, budget)
        turn = await chat.prepare(user_id, uuid.UUID(conversation_id), "How many retries?")
        task = asyncio.create_task(chat.stream(turn, emit))
        await asyncio.wait_for(three_deltas.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    _, answer = await stored(database, conversation_id)
    sent = "".join(data["text"] for name, data in received if name == "delta")
    assert answer.finish_reason == "client_disconnect"
    assert answer.content.startswith(sent) and answer.content != ANSWER
    assert answer.usage is None  # the final usage never arrived
