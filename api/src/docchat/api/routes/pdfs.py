"""Every route acts on the caller's PDFs only."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, UploadFile, status

from docchat.api.deps import CurrentUserId, PdfServiceDep, limit_uploads
from docchat.api.schemas.common import problems
from docchat.api.schemas.pdfs import PdfDetailOut, PdfOut, PdfPage
from docchat.db.models import PdfStatus

router = APIRouter(prefix="/pdfs", tags=["pdfs"])


@router.get("")
async def list_pdfs(
    user_id: CurrentUserId,
    pdfs: PdfServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: PdfStatus | None = None,
) -> PdfPage:
    listings, total = await pdfs.list(user_id, limit=limit, offset=offset, status=status)
    return PdfPage(
        items=[PdfOut.of(listing) for listing in listings], total=total, limit=limit, offset=offset
    )


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(limit_uploads)],
    responses=problems(409, 413, 415, 422, 429, 503),
)
async def upload_pdf(file: UploadFile, user_id: CurrentUserId, pdfs: PdfServiceDep) -> PdfOut:
    """Accepted, not created: the PDF is stored and queued as `pending`; poll its status until
    it is `ready` (or `failed`)."""
    # UploadFile spools to disk past 1 MB, so a 20 MB upload does not sit in memory.
    size = file.size if file.size is not None else file.file.seek(0, 2)
    file.file.seek(0)
    listing = await pdfs.upload(
        user_id, filename=file.filename or "document.pdf", file=file.file, size=size
    )
    return PdfOut.of(listing)


@router.get("/{pdf_id}", responses=problems(404))
async def get_pdf(pdf_id: uuid.UUID, user_id: CurrentUserId, pdfs: PdfServiceDep) -> PdfDetailOut:
    return PdfDetailOut.of_detail(await pdfs.get(user_id, pdf_id))


@router.delete("/{pdf_id}", status_code=status.HTTP_204_NO_CONTENT, responses=problems(404))
async def delete_pdf(pdf_id: uuid.UUID, user_id: CurrentUserId, pdfs: PdfServiceDep) -> None:
    """Deletes the PDF, its vectors, its stored file and its conversations."""
    await pdfs.delete(user_id, pdf_id)
