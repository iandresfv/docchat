"""`ObjectStorage` on any S3-compatible service: Garage in the cluster, AWS S3 or R2 in
production."""

import mimetypes
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, BinaryIO, Self
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from docchat.core.errors import NotFound

if TYPE_CHECKING:
    # Type stubs, a development dependency: absent from the image, needed only by mypy.
    from mypy_boto3_s3 import S3Client


class S3Storage:
    def __init__(self, *, client: "S3Client", presign_client: "S3Client", bucket: str) -> None:
        self._client = client
        # Presigned URLs embed the host they were signed for, and the browser must reach it: the
        # cluster-internal endpoint (http://docchat-garage:3900) would not do. Presigning is a
        # local computation, so this client never sends a request.
        self._presign = presign_client
        self._bucket = bucket

    @classmethod
    def connect(
        cls,
        *,
        endpoint_url: str | None,
        public_endpoint_url: str | None,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        bucket: str,
    ) -> Self:
        config = Config(
            signature_version="s3v4",
            # bucket in the path (http://host/bucket/key): Garage serves no per-bucket hostnames.
            s3={"addressing_style": "path"},
            connect_timeout=2,
            read_timeout=30,
            retries={"max_attempts": 3, "mode": "standard"},
        )
        session = boto3.session.Session(
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )
        return cls(
            client=session.client("s3", endpoint_url=endpoint_url, config=config),
            presign_client=session.client(
                "s3", endpoint_url=public_endpoint_url or endpoint_url, config=config
            ),
            bucket=bucket,
        )

    def put(self, key: str, data: BinaryIO, *, content_type: str, size: int) -> None:
        # Multipart above 8 MB, handled by boto3; size matters only to a backend that needs it.
        self._client.upload_fileobj(
            data, self._bucket, key, ExtraArgs={"ContentType": content_type}
        )

    @contextmanager
    def open(self, key: str) -> Iterator[BinaryIO]:
        # Downloaded to a temporary file on disk: a 20 MB PDF stays out of the worker's memory.
        with tempfile.TemporaryFile() as file:
            try:
                self._client.download_fileobj(self._bucket, key, file)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey"}:
                    raise NotFound(f"No stored object {key!r}.") from exc
                raise
            file.seek(0)
            yield file

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)  # no error if it is gone

    def presigned_url(self, key: str, *, ttl_seconds: int, filename: str) -> str:
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return self._presign.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                # Shown in the browser, not downloaded, under the name the user uploaded.
                "ResponseContentDisposition": inline_disposition(filename),
                "ResponseContentType": content_type,
            },
            ExpiresIn=ttl_seconds,
        )

    def healthcheck(self) -> bool:
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except (ClientError, BotoCoreError):
            return False
        return True


def inline_disposition(filename: str) -> str:
    """RFC 6266: an ASCII fallback name, plus the exact name percent-encoded as UTF-8."""
    fallback = filename.encode("ascii", "replace").decode().replace('"', "").replace("?", "_")
    return f"inline; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"
