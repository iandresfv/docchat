import io
from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
from moto import mock_aws

from docchat.adapters.storage.s3_storage import S3Storage, inline_disposition
from docchat.core.errors import NotFound

BUCKET = "docchat"


@pytest.fixture
def storage() -> Iterator[S3Storage]:
    # moto answers boto3's calls in memory. Requests go to AWS's default endpoint, which moto
    # intercepts; links name the endpoint a browser would use.
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=BUCKET)
        yield S3Storage.connect(
            endpoint_url=None,
            public_endpoint_url="http://localhost:3900",
            region="us-east-1",
            access_key_id="test",
            secret_access_key="test",
            bucket=BUCKET,
        )


def test_put_then_open_returns_the_same_bytes(storage: S3Storage) -> None:
    storage.put("pdfs/u/p.pdf", io.BytesIO(b"%PDF-1.7 x"), content_type="application/pdf", size=10)

    with storage.open("pdfs/u/p.pdf") as file:
        assert file.read() == b"%PDF-1.7 x"


def test_open_a_missing_key_is_not_found(storage: S3Storage) -> None:
    with pytest.raises(NotFound), storage.open("pdfs/u/missing.pdf"):
        pass


def test_delete_removes_the_object_and_is_idempotent(storage: S3Storage) -> None:
    storage.put("a.pdf", io.BytesIO(b"x"), content_type="application/pdf", size=1)

    storage.delete("a.pdf")
    storage.delete("a.pdf")

    with pytest.raises(NotFound), storage.open("a.pdf"):
        pass


def test_a_presigned_link_names_the_public_endpoint_and_the_filename(storage: S3Storage) -> None:
    url = storage.presigned_url("pdfs/u/p.pdf", ttl_seconds=600, filename="Informe año.pdf")

    split = urlsplit(url)
    query = parse_qs(split.query)
    assert (
        f"{split.scheme}://{split.netloc}{split.path}"
        == "http://localhost:3900/docchat/pdfs/u/p.pdf"
    )
    assert query["X-Amz-Expires"] == ["600"]
    assert query["response-content-type"] == ["application/pdf"]
    assert query["response-content-disposition"] == [inline_disposition("Informe año.pdf")]


def test_inline_disposition_has_an_ascii_fallback_and_the_exact_name() -> None:
    assert inline_disposition('Informe "año".pdf') == (
        "inline; filename=\"Informe a_o.pdf\"; filename*=UTF-8''Informe%20%22a%C3%B1o%22.pdf"
    )


def test_healthcheck_reports_whether_the_bucket_answers(storage: S3Storage) -> None:
    assert storage.healthcheck()
    storage._client.delete_bucket(Bucket=BUCKET)
    assert not storage.healthcheck()
