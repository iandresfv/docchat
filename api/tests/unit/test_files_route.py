import io
from urllib.parse import urlsplit

import httpx

from docchat.adapters.storage.fs_storage import FsStorage


def stored(storage: FsStorage) -> str:
    storage.put("pdfs/u/p.pdf", io.BytesIO(b"%PDF-1.7 x"), content_type="application/pdf", size=10)
    return storage.presigned_url("pdfs/u/p.pdf", ttl_seconds=600, filename="Report.pdf")


async def test_a_signed_link_serves_the_file_inline(
    client: httpx.AsyncClient, storage: FsStorage
) -> None:
    response = await client.get(stored(storage))

    assert response.status_code == 200
    assert response.content == b"%PDF-1.7 x"
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="Report.pdf"'


async def test_a_tampered_link_is_forbidden(client: httpx.AsyncClient, storage: FsStorage) -> None:
    url = stored(storage).replace("filename=Report.pdf", "filename=Other.pdf")

    response = await client.get(url)

    assert response.status_code == 403
    assert response.json()["type"].endswith("/forbidden")


async def test_a_link_to_a_deleted_file_is_not_found(
    client: httpx.AsyncClient, storage: FsStorage
) -> None:
    url = stored(storage)
    storage.delete("pdfs/u/p.pdf")

    response = await client.get(url)

    assert response.status_code == 404
    assert urlsplit(url).path.startswith("/api/v1/files/pdfs/u/p.pdf")
