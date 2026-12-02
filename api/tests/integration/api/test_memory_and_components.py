import uuid
from collections.abc import Callable, Sequence

import httpx
from sqlalchemy import select

from docchat.db.models import Conversation
from docchat.db.session import Database
from tests.conftest import FakeAnthropic

from .conftest import Account, SignUp

type MakePdf = Callable[[Sequence[str]], bytes]


async def conversation(
    client: httpx.AsyncClient, account: Account, make_pdf: MakePdf, memory: str
) -> str:
    files = {"file": ("doc.pdf", make_pdf(["Some text."]), "application/pdf")}
    pdf_id = (await client.post("/api/v1/pdfs", files=files, headers=account.headers)).json()["id"]
    response = await client.post(
        f"/api/v1/pdfs/{pdf_id}/conversations",
        json={"components": {"memory": memory}},
        headers=account.headers,
    )
    return str(response.json()["id"])


async def test_the_summary_memory_stores_a_summary_after_four_turns(
    client: httpx.AsyncClient,
    sign_up: SignUp,
    make_pdf: MakePdf,
    chat_model: FakeAnthropic,
    database: Database,
) -> None:
    ana = await sign_up("ana@example.com")
    conversation_id = await conversation(client, ana, make_pdf, "summary")
    url = f"/api/v1/conversations/{conversation_id}/messages"
    for n in range(4):
        assert (
            await client.post(url, json={"content": f"q{n}"}, headers=ana.headers)
        ).status_code == 201
    chat_model.prompts.clear()

    fifth = await client.post(url, json={"content": "q4"}, headers=ana.headers)

    async with database.session() as session:
        row = await session.scalar(
            select(Conversation).where(Conversation.id == uuid.UUID(conversation_id))
        )
    assert row is not None and row.summary_upto_seq == 6 and row.summary
    summarize, _condense, generate = chat_model.prompts
    assert "<new_turns>" in summarize[-1].text
    assert "<conversation_summary>" in generate[1].text  # folded into the first kept question
    # The summary call is part of the answer's cost: three calls of 100 in.
    assert fifth.json()["assistant_message"]["usage"]["input_tokens"] == 300


async def test_the_window_memory_passes_the_last_six_messages(
    client: httpx.AsyncClient, sign_up: SignUp, make_pdf: MakePdf, chat_model: FakeAnthropic
) -> None:
    ana = await sign_up("ana@example.com")
    conversation_id = await conversation(client, ana, make_pdf, "window_6")
    url = f"/api/v1/conversations/{conversation_id}/messages"
    for n in range(4):
        await client.post(url, json={"content": f"q{n}"}, headers=ana.headers)
    chat_model.prompts.clear()

    await client.post(url, json={"content": "q4"}, headers=ana.headers)

    _, generate = chat_model.prompts
    history = generate[1:-1]  # between the system prompt and the excerpts
    assert len(history) == 6 and history[0].text == "q1"


async def test_the_component_catalog_lists_every_arm_and_which_are_enabled(
    client: httpx.AsyncClient, sign_up: SignUp
) -> None:
    ana = await sign_up("ana@example.com")

    catalog = (await client.get("/api/v1/experiments/components", headers=ana.headers)).json()

    assert [arm["id"] for arm in catalog["memory"]] == ["buffer", "window_6", "summary"]
    assert {arm["id"]: arm["enabled"] for arm in catalog["llm"]} == {
        "haiku-5-5": True,
        "haiku-4-5": True,
        "sonnet-5-5": False,
    }
    assert (await client.get("/api/v1/experiments/components")).status_code == 401
