"""Deleting an account: everything it holds goes, what it spent stays counted."""

import uuid
from collections.abc import Callable, Sequence

import httpx
from sqlalchemy import select

from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.db.models import UsageEvent
from docchat.db.session import Database

from .conftest import PASSWORD, Account, SignUp

type MakePdf = Callable[[Sequence[str]], bytes]


async def upload(client: httpx.AsyncClient, account: Account, content: bytes) -> str:
    files = {"file": ("doc.pdf", content, "application/pdf")}
    response = await client.post("/api/v1/pdfs", files=files, headers=account.headers)
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


async def test_deleting_the_account_removes_its_pdfs_files_vectors_and_sessions(
    client: httpx.AsyncClient, sign_up: SignUp, make_pdf: MakePdf, index: InMemoryIndex
) -> None:
    ana = await sign_up("ana@example.com")
    pdf_id = await upload(client, ana, make_pdf(["One.", "Two."]))
    detail = (await client.get(f"/api/v1/pdfs/{pdf_id}", headers=ana.headers)).json()

    response = await client.delete("/api/v1/auth/me", headers=ana.headers)

    assert response.status_code == 204
    assert 'docchat_refresh=""' in response.headers["set-cookie"]
    assert index.count(uuid.UUID(pdf_id)) == 0
    assert (await client.get(detail["download_url"])).status_code == 404
    assert (await client.get("/api/v1/auth/me", headers=ana.headers)).status_code == 401
    client.cookies.set("docchat_refresh", ana.refresh_token, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401
    signin = {"email": ana.email, "password": PASSWORD}
    assert (await client.post("/api/v1/auth/signin", json=signin)).status_code == 401


async def test_other_accounts_keep_everything(
    client: httpx.AsyncClient, sign_up: SignUp, make_pdf: MakePdf, index: InMemoryIndex
) -> None:
    ana = await sign_up("ana@example.com")
    bob = await sign_up("bob@example.com")
    await upload(client, ana, make_pdf(["Ana's."]))
    bobs = await upload(client, bob, make_pdf(["Bob's."]))

    await client.delete("/api/v1/auth/me", headers=ana.headers)

    listed = (await client.get("/api/v1/pdfs", headers=bob.headers)).json()
    assert [pdf["id"] for pdf in listed["items"]] == [bobs]
    assert index.count(uuid.UUID(bobs)) == 1


async def test_what_the_account_spent_stays_in_the_ledger_without_it(
    client: httpx.AsyncClient, sign_up: SignUp, make_pdf: MakePdf, database: Database
) -> None:
    ana = await sign_up("ana@example.com")
    pdf_id = await upload(client, ana, make_pdf(["Ingestion retries three times."]))
    conversation = await client.post(
        f"/api/v1/pdfs/{pdf_id}/conversations", json={}, headers=ana.headers
    )
    asked = await client.post(
        f"/api/v1/conversations/{conversation.json()['id']}/messages",
        json={"content": "How many retries?"},
        headers=ana.headers,
    )
    assert asked.status_code == 201, asked.text

    await client.delete("/api/v1/auth/me", headers=ana.headers)

    async with database.session() as session:
        events = list(await session.scalars(select(UsageEvent)))
    rows = sorted((e.kind, e.user_id, e.tokens, e.pages) for e in events)
    assert rows == [("answer", None, 120, 0), ("ingestion", None, 0, 1)]
    assert sum(e.cost_usd for e in events) > 0


async def test_deleting_needs_a_signed_in_user(client: httpx.AsyncClient) -> None:
    assert (await client.delete("/api/v1/auth/me")).status_code == 401
