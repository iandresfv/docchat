import asyncio
import random
import uuid
from collections.abc import Callable, Sequence
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from typer.testing import CliRunner

from docchat import cli
from docchat.core.settings import Settings
from docchat.db.models import Conversation, Message, MessageRole, Score
from docchat.db.session import Database

from .conftest import Account, SignUp

type MakePdf = Callable[[Sequence[str]], bytes]


@pytest.fixture
async def ana(sign_up: SignUp) -> Account:
    return await sign_up("ana@example.com")


@pytest.fixture
async def pdf_id(client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf) -> str:
    files = {"file": ("doc.pdf", make_pdf(["Some text."]), "application/pdf")}
    return str((await client.post("/api/v1/pdfs", files=files, headers=ana.headers)).json()["id"])


async def answered(client: httpx.AsyncClient, account: Account, pdf_id: str) -> dict[str, Any]:
    conversation = await client.post(
        f"/api/v1/pdfs/{pdf_id}/conversations", json={}, headers=account.headers
    )
    turn = await client.post(
        f"/api/v1/conversations/{conversation.json()['id']}/messages",
        json={"content": "How many retries?"},
        headers=account.headers,
    )
    body: dict[str, Any] = turn.json()
    return body


async def test_scoring_an_answer_and_scoring_it_again_replaces_the_thumb(
    client: httpx.AsyncClient, ana: Account, pdf_id: str
) -> None:
    turn = await answered(client, ana, pdf_id)
    url = f"/api/v1/messages/{turn['assistant_message']['id']}/score"

    first = await client.put(url, json={"value": 1}, headers=ana.headers)
    second = await client.put(url, json={"value": -1, "comment": "Wrong page"}, headers=ana.headers)
    conversation = (
        await client.get(
            f"/api/v1/conversations/{turn['assistant_message']['conversation_id']}",
            headers=ana.headers,
        )
    ).json()

    assert first.status_code == 200 and first.json()["value"] == 1
    assert second.json() == {
        "message_id": turn["assistant_message"]["id"],
        "value": -1,
        "comment": "Wrong page",
    }
    assert conversation["messages"][1]["score"] == {"value": -1, "comment": "Wrong page"}


async def test_only_an_owned_answer_can_be_scored_with_a_valid_thumb(
    client: httpx.AsyncClient, ana: Account, pdf_id: str, sign_up: SignUp
) -> None:
    turn = await answered(client, ana, pdf_id)
    answer_url = f"/api/v1/messages/{turn['assistant_message']['id']}/score"
    bob = await sign_up("bob@example.com")

    question = await client.put(
        f"/api/v1/messages/{turn['user_message']['id']}/score",
        json={"value": 1},
        headers=ana.headers,
    )
    strangers = await client.put(answer_url, json={"value": 1}, headers=bob.headers)
    zero = await client.put(answer_url, json={"value": 0}, headers=ana.headers)
    essay = await client.put(
        answer_url, json={"value": 1, "comment": "x" * 501}, headers=ana.headers
    )

    assert question.status_code == 422
    assert question.json()["errors"] == [
        {"loc": ["path", "message_id"], "msg": "only answers can be scored"}
    ]
    assert strangers.status_code == 404
    assert zero.status_code == 422 and essay.status_code == 422


async def test_deleting_a_score_is_idempotent(
    client: httpx.AsyncClient, ana: Account, pdf_id: str
) -> None:
    turn = await answered(client, ana, pdf_id)
    url = f"/api/v1/messages/{turn['assistant_message']['id']}/score"
    await client.put(url, json={"value": 1}, headers=ana.headers)

    assert (await client.delete(url, headers=ana.headers)).status_code == 204
    assert (await client.delete(url, headers=ana.headers)).status_code == 204
    gone = f"/api/v1/messages/{uuid.uuid4()}/score"
    assert (await client.delete(gone, headers=ana.headers)).status_code == 404


async def scored_conversation(
    database: Database,
    user_id: uuid.UUID,
    pdf_id: str,
    arms: tuple[str, str, str],
    values: list[int],
    *,
    pinned: bool = False,
) -> None:
    async with database.session() as session:
        conversation = Conversation(
            pdf_id=uuid.UUID(pdf_id),
            user_id=user_id,
            title="fixture",
            llm=arms[0],
            retriever=arms[1],
            memory=arms[2],
            pinned=pinned,
        )
        session.add(conversation)
        await session.flush()
        for seq, value in enumerate(values, start=1):
            answer = Message(
                conversation_id=conversation.id,
                seq=seq,
                role=MessageRole.ASSISTANT,
                content="a",
            )
            session.add(answer)
            await session.flush()
            session.add(
                Score(
                    message_id=answer.id,
                    conversation_id=conversation.id,
                    user_id=user_id,
                    value=value,
                )
            )
        await session.commit()


async def test_the_summary_matches_a_hand_computed_fixture(
    client: httpx.AsyncClient,
    ana: Account,
    pdf_id: str,
    database: Database,
    app: FastAPI,
) -> None:
    user_id = _user_id(ana, app.state.settings)
    a = ("haiku-5-5", "mmr_k8", "buffer")
    b = ("haiku-4-5", "sim_k4", "buffer")
    await scored_conversation(database, user_id, pdf_id, a, [1, 1, -1])
    await scored_conversation(database, user_id, pdf_id, a, [1])
    await scored_conversation(database, user_id, pdf_id, b, [-1, -1])
    await scored_conversation(database, user_id, pdf_id, b, [1, 1], pinned=True)

    summary = (await client.get("/api/v1/experiments/summary", headers=ana.headers)).json()
    pinned = (
        await client.get(
            "/api/v1/experiments/summary",
            params={"include_pinned": True},
            headers=ana.headers,
        )
    ).json()

    assert summary["combinations"] == [
        {"llm": "haiku-4-5", "retriever": "sim_k4", "memory": "buffer", "conversations": 1,
         "scores": 2, "mean": -1.0, "up": 0, "down": 2},
        {"llm": "haiku-5-5", "retriever": "mmr_k8", "memory": "buffer", "conversations": 2,
         "scores": 4, "mean": 0.5, "up": 3, "down": 1},
    ]  # fmt: skip
    assert summary["marginals"]["memory"] == [
        {"arm": "buffer", "scores": 6, "mean": 0.0, "up": 3, "down": 3}
    ]
    assert {m["arm"]: m["mean"] for m in summary["marginals"]["retriever"]} == {
        "mmr_k8": 0.5,
        "sim_k4": -1.0,
    }
    assert pinned["combinations"][0]["conversations"] == 2
    assert pinned["combinations"][0]["mean"] == 0.0


async def test_new_conversations_get_the_arm_that_scores_best(
    client: httpx.AsyncClient,
    ana: Account,
    pdf_id: str,
    database: Database,
    app: FastAPI,
) -> None:
    settings: Settings = app.state.settings
    settings.selection_enabled = True
    settings.selection_epsilon = 0.0
    settings.selection_min_samples = 3
    app.state.resources.rng = random.Random(5)
    user_id = _user_id(ana, settings)
    for retriever, values in [
        ("mmr_k8", [1, 1, 1, 1]),
        ("sim_k4", [-1, -1, 1]),
        ("mmr_k4", [-1] * 3),
    ]:
        await scored_conversation(
            database, user_id, pdf_id, ("haiku-5-5", retriever, "buffer"), values
        )

    picks = [
        (
            await client.post(f"/api/v1/pdfs/{pdf_id}/conversations", json={}, headers=ana.headers)
        ).json()
        for _ in range(5)
    ]

    assert {p["components"]["retriever"] for p in picks} == {"mmr_k8"}
    assert not any(p["pinned"] for p in picks)


async def test_seed_experiments_fills_the_summary(
    client: httpx.AsyncClient,
    ana: Account,
    pdf_id: str,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "get_settings", lambda: app.state.settings)

    # The command runs its own event loop (asyncio.run): in a thread, off the test's loop.
    result = await asyncio.to_thread(
        CliRunner().invoke,
        cli.app,
        ["seed", "experiments", "--email", ana.email, "--conversations", "12"],
    )

    assert result.exit_code == 0, result.output
    assert "seeded 12 conversations, 36 rated answers" in result.output
    summary = (await client.get("/api/v1/experiments/summary", headers=ana.headers)).json()
    assert sum(c["scores"] for c in summary["combinations"]) == 36


def _user_id(account: Account, settings: Settings) -> uuid.UUID:
    from docchat.core.security import decode_access_token

    return decode_access_token(account.access_token, settings)
