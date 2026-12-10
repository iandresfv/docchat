"""Expiring links to stored files for the filesystem backend; S3 signs its own (presigned URLs).

A link carries the object key, an expiry time, the download filename and an HMAC-SHA256 of the
three. Changing any of them breaks the signature, and the key that signs is the server's alone,
so a link cannot be forged or extended.
"""

import hashlib
import hmac
import time
from urllib.parse import quote, urlencode

from docchat.core.errors import ErrorCode, Forbidden

FILES_PATH = "/api/v1/files"


class UrlSigner:
    def __init__(self, secret: str) -> None:
        # A key of its own, derived from the secret: a link signature can never double as any
        # other value signed with the same secret (a JWT, for one).
        self._key = hmac.new(secret.encode(), b"docchat file links", hashlib.sha256).digest()

    def sign(self, key: str, *, filename: str, ttl_seconds: int, now: float | None = None) -> str:
        expires = int((time.time() if now is None else now) + ttl_seconds)
        signature = self._mac(key, expires, filename)
        query = urlencode({"expires": expires, "filename": filename, "signature": signature})
        return f"{FILES_PATH}/{quote(key)}?{query}"

    def verify(
        self, key: str, *, expires: int, filename: str, signature: str, now: float | None = None
    ) -> None:
        """Raises `Forbidden` when the signature does not match or the link has expired."""
        # compare_digest takes as long whatever the inputs: no timing hint about the right MAC.
        if not hmac.compare_digest(self._mac(key, expires, filename), signature):
            raise Forbidden("The link is not valid.", code=ErrorCode.LINK_INVALID)
        if (time.time() if now is None else now) > expires:
            raise Forbidden("The link has expired: ask for a new one.", code=ErrorCode.LINK_EXPIRED)

    def _mac(self, key: str, expires: int, filename: str) -> str:
        message = f"{key}\n{expires}\n{filename}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()
