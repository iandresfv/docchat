from urllib.parse import parse_qs, urlsplit

import pytest

from docchat.core.errors import Forbidden
from docchat.core.signed_urls import UrlSigner

NOW = 1_800_000_000.0
signer = UrlSigner("a-test-secret")


def parts(url: str) -> tuple[str, int, str, str]:
    split = urlsplit(url)
    query = {name: values[0] for name, values in parse_qs(split.query).items()}
    key = split.path.removeprefix("/api/v1/files/")
    return key, int(query["expires"]), query["filename"], query["signature"]


def test_a_signed_link_verifies_until_it_expires() -> None:
    url = signer.sign("pdfs/u/p.pdf", filename="Report.pdf", ttl_seconds=600, now=NOW)
    key, expires, filename, signature = parts(url)

    assert key == "pdfs/u/p.pdf" and expires == NOW + 600 and filename == "Report.pdf"
    signer.verify(key, expires=expires, filename=filename, signature=signature, now=NOW + 599)
    with pytest.raises(Forbidden, match="expired") as expired:
        signer.verify(key, expires=expires, filename=filename, signature=signature, now=NOW + 601)
    assert expired.value.code == "link-expired"


@pytest.mark.parametrize(
    "tamper",
    [
        lambda k, e, f, s: ("pdfs/u/other.pdf", e, f, s),
        lambda k, e, f, s: (k, e + 3600, f, s),
        lambda k, e, f, s: (k, e, "evil.html", s),
        lambda k, e, f, s: (k, e, f, "0" * 64),
    ],
    ids=["key", "expiry", "filename", "signature"],
)
def test_changing_any_part_of_the_link_breaks_it(tamper) -> None:  # type: ignore[no-untyped-def]
    key, expires, filename, signature = tamper(
        *parts(signer.sign("pdfs/u/p.pdf", filename="Report.pdf", ttl_seconds=600, now=NOW))
    )

    with pytest.raises(Forbidden, match="not valid"):
        signer.verify(key, expires=expires, filename=filename, signature=signature, now=NOW)


def test_another_secret_does_not_verify() -> None:
    key, expires, filename, signature = parts(
        UrlSigner("another-secret").sign("k", filename="f.pdf", ttl_seconds=60, now=NOW)
    )

    with pytest.raises(Forbidden):
        signer.verify(key, expires=expires, filename=filename, signature=signature, now=NOW)
