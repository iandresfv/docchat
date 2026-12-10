import uuid
from collections.abc import Callable, Sequence
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.settings import Settings

from .conftest import Account, SignUp

PDFS = "/api/v1/pdfs"
type MakePdf = Callable[[Sequence[str]], bytes]


@pytest.fixture
async def ana(sign_up: SignUp) -> Account:
    return await sign_up("ana@example.com")


async def upload(
    client: httpx.AsyncClient, account: Account, content: bytes, name: str = "Report.pdf"
) -> httpx.Response:
    files = {"file": (name, content, "application/pdf")}
    return await client.post(PDFS, files=files, headers=account.headers)


def problem_slug(response: httpx.Response) -> str:
    body: dict[str, Any] = response.json()
    return str(body["type"]).rsplit("/", 1)[1]


async def test_upload_is_accepted_as_pending_and_becomes_ready(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf
) -> None:
    response = await upload(client, ana, make_pdf(["One.", "Two."]))

    assert response.status_code == 202, response.text
    pdf = response.json()
    assert pdf["status"] == "pending"
    assert (pdf["name"], pdf["page_count"], pdf["conversation_count"]) == ("Report.pdf", None, 0)

    detail = (await client.get(f"{PDFS}/{pdf['id']}", headers=ana.headers)).json()
    assert (detail["status"], detail["page_count"], detail["chunk_count"]) == ("ready", 2, 2)
    assert detail["ingested_at"] is not None


async def test_the_download_link_serves_the_uploaded_file(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf
) -> None:
    content = make_pdf(["One."])
    pdf = (await upload(client, ana, content)).json()

    detail = (await client.get(f"{PDFS}/{pdf['id']}", headers=ana.headers)).json()
    downloaded = await client.get(detail["download_url"])

    assert downloaded.status_code == 200
    assert downloaded.content == content
    assert downloaded.headers["content-disposition"] == 'inline; filename="Report.pdf"'


async def test_a_pdf_without_text_ends_failed_with_the_reason(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf
) -> None:
    pdf = (await upload(client, ana, make_pdf([""]))).json()

    detail = (await client.get(f"{PDFS}/{pdf['id']}", headers=ana.headers)).json()

    assert detail["status"] == "failed"
    assert detail["error"].startswith("The PDF has no text layer")
    assert (detail["error_code"], detail["error_params"]) == ("pdf-without-text", None)


async def test_upload_rejects_what_is_not_an_acceptable_pdf(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf, app: FastAPI
) -> None:
    settings: Settings = app.state.settings
    settings.max_pdf_pages = 2
    settings.max_upload_bytes = 2000

    not_pdf = await upload(client, ana, b"<html></html>", name="page.html")
    broken = await upload(client, ana, b"%PDF-1.7 and nothing else")
    too_long = await upload(client, ana, make_pdf(["1", "2", "3"]))
    too_big = await upload(client, ana, make_pdf(["x" * 3000]))
    no_file = await client.post(PDFS, headers=ana.headers)

    assert (not_pdf.status_code, problem_slug(not_pdf)) == (415, "unsupported-media-type")
    assert (broken.status_code, problem_slug(broken)) == (422, "validation-error")
    assert too_long.status_code == 422 and "3 pages" in too_long.json()["detail"]
    assert (not_pdf.json()["code"], broken.json()["code"]) == ("not-a-pdf", "pdf-unreadable")
    assert too_long.json()["code"] == "too-many-pages"
    assert too_long.json()["params"] == {"pages": 3, "limit": 2}
    assert too_big.json()["code"] == "file-too-large"
    assert too_big.json()["params"] == {"limit": 2000}
    assert (too_big.status_code, problem_slug(too_big)) == (413, "payload-too-large")
    assert no_file.status_code == 422
    assert no_file.json()["errors"][0]["loc"] == ["body", "file"]


async def test_uploads_are_rate_limited_per_user(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf, app: FastAPI
) -> None:
    app.state.settings.rate_limit_uploads_per_hour = 2
    for _ in range(2):
        assert (await upload(client, ana, make_pdf(["One."]))).status_code == 202

    response = await upload(client, ana, make_pdf(["One."]))

    assert (response.status_code, problem_slug(response)) == (429, "rate-limited")
    assert int(response.headers["retry-after"]) <= 3600
    assert response.json()["code"] == "too-many-uploads"
    assert response.json()["params"] == {"retryAfter": int(response.headers["retry-after"])}


async def test_a_user_cannot_keep_more_than_their_storage(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf, app: FastAPI
) -> None:
    content = make_pdf(["One."])
    app.state.settings.user_storage_bytes = len(content) * 2
    first = (await upload(client, ana, content)).json()["id"]
    assert (await upload(client, ana, content)).status_code == 202

    full = await upload(client, ana, content)
    await client.delete(f"{PDFS}/{first}", headers=ana.headers)
    room_again = await upload(client, ana, content)

    assert (full.status_code, problem_slug(full)) == (409, "conflict")
    assert full.json()["code"] == "storage-full"
    assert full.json()["params"] == {"used": len(content) * 2, "limit": len(content) * 2}
    assert room_again.status_code == 202


async def test_pages_per_day_are_capped_per_user_and_for_everyone(
    client: httpx.AsyncClient, ana: Account, sign_up: SignUp, make_pdf: MakePdf, app: FastAPI
) -> None:
    app.state.settings.user_daily_pages = 3
    app.state.settings.global_daily_pages = 5
    bob = await sign_up("bob@example.com")
    pdf_id = (await upload(client, ana, make_pdf(["1", "2"]))).json()["id"]
    await client.delete(f"{PDFS}/{pdf_id}", headers=ana.headers)

    anas = await upload(client, ana, make_pdf(["3", "4"]))
    assert (await upload(client, bob, make_pdf(["1", "2", "3"]))).status_code == 202
    bobs = await upload(client, bob, make_pdf(["4"]))

    assert (anas.status_code, problem_slug(anas)) == (429, "budget-exceeded")
    assert "2 of today's 3 pages" in anas.json()["detail"]
    assert anas.json()["code"] == "daily-pages-spent"
    assert anas.json()["params"] == {"used": 2, "limit": 3}
    assert (bobs.status_code, problem_slug(bobs)) == (429, "budget-exceeded")
    assert 0 < int(bobs.headers["retry-after"]) <= 86_400


async def test_list_pages_filters_and_validates_its_parameters(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf
) -> None:
    ids = [(await upload(client, ana, make_pdf([f"Doc {i}."]))).json()["id"] for i in range(3)]
    failed = (await upload(client, ana, make_pdf([""]))).json()["id"]

    first = (await client.get(PDFS, params={"limit": 2}, headers=ana.headers)).json()
    second = (await client.get(PDFS, params={"limit": 2, "offset": 2}, headers=ana.headers)).json()
    only_failed = (await client.get(PDFS, params={"status": "failed"}, headers=ana.headers)).json()
    bad = await client.get(PDFS, params={"limit": 0, "status": "lost"}, headers=ana.headers)

    assert (first["total"], first["limit"], first["offset"]) == (4, 2, 0)
    assert [p["id"] for p in first["items"] + second["items"]] == [failed, *reversed(ids)]
    assert [p["id"] for p in only_failed["items"]] == [failed]
    assert bad.status_code == 422
    assert {tuple(e["loc"]) for e in bad.json()["errors"]} == {
        ("query", "limit"),
        ("query", "status"),
    }


async def test_another_users_pdf_does_not_exist_for_them(
    client: httpx.AsyncClient, ana: Account, sign_up: SignUp, make_pdf: MakePdf
) -> None:
    bob = await sign_up("bob@example.com")
    pdf_id = (await upload(client, ana, make_pdf(["Mine."]))).json()["id"]

    seen = await client.get(f"{PDFS}/{pdf_id}", headers=bob.headers)
    deleted = await client.delete(f"{PDFS}/{pdf_id}", headers=bob.headers)
    listed = (await client.get(PDFS, headers=bob.headers)).json()

    assert (seen.status_code, problem_slug(seen)) == (404, "not-found")
    assert seen.json()["detail"] == f"PDF {pdf_id} does not exist."
    assert deleted.status_code == 404
    assert listed["total"] == 0
    assert (await client.get(f"{PDFS}/{pdf_id}", headers=ana.headers)).status_code == 200


async def test_every_route_needs_a_signed_in_user(client: httpx.AsyncClient) -> None:
    some_id = "00000000-0000-4000-8000-000000000001"
    responses = [
        await client.get(PDFS),
        await client.post(PDFS, files={"file": ("a.pdf", b"%PDF-", "application/pdf")}),
        await client.get(f"{PDFS}/{some_id}"),
        await client.delete(f"{PDFS}/{some_id}"),
    ]

    assert [r.status_code for r in responses] == [401, 401, 401, 401]


async def test_delete_removes_the_pdf_its_vectors_and_its_file(
    client: httpx.AsyncClient, ana: Account, make_pdf: MakePdf, index: InMemoryIndex
) -> None:
    pdf_id = (await upload(client, ana, make_pdf(["One.", "Two."]))).json()["id"]
    link = (await client.get(f"{PDFS}/{pdf_id}", headers=ana.headers)).json()["download_url"]

    response = await client.delete(f"{PDFS}/{pdf_id}", headers=ana.headers)

    assert response.status_code == 204
    assert (await client.get(f"{PDFS}/{pdf_id}", headers=ana.headers)).status_code == 404
    assert index.count(uuid.UUID(pdf_id)) == 0
    assert (await client.get(link)).status_code == 404
