"""Object storage for uploaded PDFs. Keys look like `pdfs/{user_id}/{pdf_id}.pdf`."""

from contextlib import AbstractContextManager
from typing import BinaryIO, Protocol


class ObjectStorage(Protocol):
    def put(self, key: str, data: BinaryIO, *, content_type: str, size: int) -> None: ...

    def open(self, key: str) -> AbstractContextManager[BinaryIO]:
        """Read an object: `with storage.open(key) as file: ...`. Raises `NotFound`."""
        ...

    def delete(self, key: str) -> None:
        """Delete an object; deleting one that does not exist is not an error."""
        ...

    def presigned_url(self, key: str, *, ttl_seconds: int, filename: str) -> str:
        """A link that opens the object in a browser for `ttl_seconds`, under `filename`."""
        ...

    def healthcheck(self) -> bool: ...
