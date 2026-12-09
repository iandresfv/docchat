"""`ObjectStorage` on a local directory: for tests and for working without a cluster."""

import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from io import BufferedWriter
from pathlib import Path
from typing import BinaryIO

from docchat.core.errors import NotFound
from docchat.core.signed_urls import UrlSigner


class FsStorage:
    def __init__(self, root: Path, *, signer: UrlSigner | None = None) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        # Links point at the API's /api/v1/files route, which checks the signature and serves
        # the file: a directory has no URLs of its own.
        self._signer = signer

    def put(self, key: str, data: BinaryIO, *, content_type: str, size: int) -> None:
        # content_type and size matter to S3; a file on disk needs neither.
        path = self._path(key)
        partial = path.with_name(path.name + ".part")
        with self._create(partial) as out:
            shutil.copyfileobj(data, out)
        partial.replace(path)  # atomic: a reader never sees half a file

    @contextmanager
    def open(self, key: str) -> Iterator[BinaryIO]:
        path = self._path(key)
        if not path.is_file():
            raise NotFound(f"No stored object {key!r}.")
        with path.open("rb") as file:
            yield file

    def delete(self, key: str) -> None:
        """Remove the file, and the folders it leaves empty: like a prefix in S3, a folder
        exists only while it holds something, so a deleted account leaves no folder named
        after it."""
        path = self._path(key)
        path.unlink(missing_ok=True)
        for folder in path.parents:
            if folder == self._root:
                break
            try:
                folder.rmdir()
            except OSError:  # not empty, or already gone
                break

    def presigned_url(self, key: str, *, ttl_seconds: int, filename: str) -> str:
        if self._signer is None:
            raise RuntimeError("FsStorage needs a signer to make links")
        return self._signer.sign(key, filename=filename, ttl_seconds=ttl_seconds)

    def signed_path(self, key: str, *, expires: int, filename: str, signature: str) -> Path:
        """The file a link points at, once its signature and expiry check out."""
        if self._signer is None:
            raise NotFound(f"No stored object {key!r}.")
        self._signer.verify(key, expires=expires, filename=filename, signature=signature)
        path = self._path(key)
        if not path.is_file():
            raise NotFound(f"No stored object {key!r}.")
        return path

    def healthcheck(self) -> bool:
        return self._root.is_dir() and os.access(self._root, os.W_OK)

    @staticmethod
    def _create(path: Path) -> BufferedWriter:
        """Open a new file for writing, creating its folders."""
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            return path.open("wb")
        except FileNotFoundError:
            # A `delete` removed the folder it had just emptied, between the two steps.
            path.parent.mkdir(parents=True, exist_ok=True)
            return path.open("wb")

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        # A key like "../../etc/passwd" must not reach outside the storage directory.
        if not path.is_relative_to(self._root) or path == self._root:
            raise ValueError(f"invalid storage key {key!r}")
        return path
