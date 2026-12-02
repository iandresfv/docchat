"""`GET /api/v1/files/{key}`: serves a stored file through a signed, expiring link, for the
filesystem backend. With S3 the browser fetches presigned URLs from the store directly."""

from fastapi import APIRouter
from fastapi.responses import FileResponse

from docchat.adapters.storage.fs_storage import FsStorage
from docchat.api.deps import ResourcesDep
from docchat.core.errors import NotFound

router = APIRouter(tags=["files"])


# Out of the OpenAPI document: clients never build these URLs, they follow `download_url`.
@router.get("/files/{key:path}", include_in_schema=False)
async def stored_file(
    key: str, expires: int, filename: str, signature: str, resources: ResourcesDep
) -> FileResponse:
    storage = resources.storage
    if not isinstance(storage, FsStorage):
        raise NotFound("Files are served by the object store.")
    path = storage.signed_path(key, expires=expires, filename=filename, signature=signature)
    return FileResponse(path, filename=filename, content_disposition_type="inline")
