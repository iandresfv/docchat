from collections.abc import Callable, Sequence
from typing import Any

import httpx
import pytest

from .conftest import Account, SignUp

type MakePdf = Callable[[Sequence[str]], bytes]


@pytest.fixture
async def ana(sign_up: SignUp) -> Account:
    return await sign_up("ana@example.com")


async def upload(
    client: httpx.AsyncClient, account: Account, make_pdf: MakePdf, pages: Sequence[str]
) -> str:
    files = {"file": ("doc.pdf", make_pdf(pages), "application/pdf")}
    response = await client.post("/api/v1/pdfs", files=files, headers=account.headers)
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


@pytest.fixture
async def ready_pdf(client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf) -> str:
    return await upload(client, ana, make_pdf, ["Some text."])  # ingested inline: ready


async def create(
    client: httpx.AsyncClient, account: Account, pdf_id: str, body: dict[str, Any] | None = None
) -> httpx.Response:
    return await client.post(
        f"/api/v1/pdfs/{pdf_id}/conversations", json=body, headers=account.headers
    )


async def test_create_assigns_the_default_arms_and_a_numbered_title(
    client: httpx.AsyncClient, ana: Account, ready_pdf: str
) -> None:
    first = await create(client, ana, ready_pdf)
    second = await create(client, ana, ready_pdf, {})

    assert first.status_code == 201, first.text
    body = first.json()
    assert body["components"] == {"llm": "haiku-5-5", "retriever": "sim_k4", "memory": "buffer"}
    assert (body["title"], body["pinned"], body["message_count"]) == ("Conversation 1", False, 0)
    assert body["last_message_at"] is None
    assert second.json()["title"] == "Conversation 2"


async def test_chosen_arms_pin_the_conversation(
    client: httpx.AsyncClient, ana: Account, ready_pdf: str
) -> None:
    response = await create(
        client, ana, ready_pdf, {"title": "  Pinned  ", "components": {"memory": "window_6"}}
    )

    body = response.json()
    assert body["components"] == {"llm": "haiku-5-5", "retriever": "sim_k4", "memory": "window_6"}
    assert (body["title"], body["pinned"]) == ("Pinned", True)


@pytest.mark.parametrize(
    ("axis", "arm"),
    [("llm", "gpt-9"), ("llm", "sonnet-5-5"), ("retriever", "bm25")],
    ids=["unknown", "disabled", "unknown-retriever"],
)
async def test_an_unknown_or_disabled_arm_is_a_422_naming_the_field(
    client: httpx.AsyncClient, ana: Account, ready_pdf: str, axis: str, arm: str
) -> None:
    response = await create(client, ana, ready_pdf, {"components": {axis: arm}})

    assert response.status_code == 422
    [error] = response.json()["errors"]
    assert error["loc"] == ["body", "components", axis]
    assert arm in error["msg"]


async def test_a_pdf_that_is_not_ready_cannot_get_a_conversation(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf
) -> None:
    failed = await upload(client, ana, make_pdf, [""])  # no text: the ingestion fails

    response = await create(client, ana, failed)

    assert response.status_code == 409
    assert response.json()["type"].endswith("/pdf-not-ready")
    assert "is failed" in response.json()["detail"]
    assert response.json()["code"] == "pdf-not-ready"
    assert response.json()["params"] == {"status": "failed"}


async def test_list_is_newest_first_and_detail_has_the_messages(
    client: httpx.AsyncClient, ana: Account, ready_pdf: str
) -> None:
    ids = [(await create(client, ana, ready_pdf)).json()["id"] for _ in range(2)]

    listed = await client.get(f"/api/v1/pdfs/{ready_pdf}/conversations", headers=ana.headers)
    detail = await client.get(f"/api/v1/conversations/{ids[0]}", headers=ana.headers)
    pdf = await client.get(f"/api/v1/pdfs/{ready_pdf}", headers=ana.headers)

    assert [c["id"] for c in listed.json()["items"]] == list(reversed(ids))
    assert detail.status_code == 200
    assert (detail.json()["id"], detail.json()["messages"]) == (ids[0], [])
    assert pdf.json()["conversation_count"] == 2


async def test_rename_trims_and_validates_the_title(
    client: httpx.AsyncClient, ana: Account, ready_pdf: str
) -> None:
    conversation_id = (await create(client, ana, ready_pdf)).json()["id"]
    url = f"/api/v1/conversations/{conversation_id}"

    renamed = await client.patch(url, json={"title": "  Chapter 3  "}, headers=ana.headers)
    blank = await client.patch(url, json={"title": "   "}, headers=ana.headers)
    too_long = await client.patch(url, json={"title": "x" * 121}, headers=ana.headers)

    assert (renamed.status_code, renamed.json()["title"]) == (200, "Chapter 3")
    assert blank.status_code == 422 and too_long.status_code == 422
    assert blank.json()["errors"][0]["loc"] == ["body", "title"]


async def test_delete_removes_the_conversation(
    client: httpx.AsyncClient, ana: Account, ready_pdf: str
) -> None:
    conversation_id = (await create(client, ana, ready_pdf)).json()["id"]
    url = f"/api/v1/conversations/{conversation_id}"

    assert (await client.delete(url, headers=ana.headers)).status_code == 204
    assert (await client.get(url, headers=ana.headers)).status_code == 404


async def test_deleting_the_pdf_deletes_its_conversations(
    client: httpx.AsyncClient, ana: Account, ready_pdf: str
) -> None:
    conversation_id = (await create(client, ana, ready_pdf)).json()["id"]

    await client.delete(f"/api/v1/pdfs/{ready_pdf}", headers=ana.headers)

    gone = await client.get(f"/api/v1/conversations/{conversation_id}", headers=ana.headers)
    assert gone.status_code == 404


async def test_another_users_conversations_and_pdfs_do_not_exist_for_them(
    client: httpx.AsyncClient, ana: Account, sign_up: SignUp, ready_pdf: str
) -> None:
    bob = await sign_up("bob@example.com")
    conversation_id = (await create(client, ana, ready_pdf)).json()["id"]
    url = f"/api/v1/conversations/{conversation_id}"

    responses = [
        await create(client, bob, ready_pdf),
        await client.get(f"/api/v1/pdfs/{ready_pdf}/conversations", headers=bob.headers),
        await client.get(url, headers=bob.headers),
        await client.patch(url, json={"title": "mine now"}, headers=bob.headers),
        await client.delete(url, headers=bob.headers),
    ]

    assert [r.status_code for r in responses] == [404] * 5
    assert (await client.get(url, headers=ana.headers)).json()["title"] == "Conversation 1"
