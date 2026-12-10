import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel, Field

from docchat.core.errors import ErrorCode
from docchat.db.models import PdfStatus
from docchat.services.pdf_service import PdfDetail, PdfListing


class PdfOut(BaseModel):
    id: uuid.UUID
    name: str
    size_bytes: int
    page_count: int | None = Field(description="Known once the PDF is ready.")
    chunk_count: int | None
    status: PdfStatus
    error: str | None = Field(description="Why the ingestion failed, written for the user.")
    error_code: ErrorCode | None = Field(
        description="`error` as a code, for a client to word it in its own language; null for "
        "a reason stored before codes existed."
    )
    error_params: dict[str, int | str] | None = Field(
        description="The numbers in `error`, by name (`pages`, `limit`)."
    )
    created_at: datetime
    ingested_at: datetime | None
    conversation_count: int

    @classmethod
    def of(cls, listing: PdfListing | PdfDetail) -> Self:
        pdf = listing.pdf
        return cls(
            id=pdf.id,
            name=pdf.name,
            size_bytes=pdf.size_bytes,
            page_count=pdf.page_count,
            chunk_count=pdf.chunk_count,
            status=pdf.status,
            error=pdf.error,
            error_code=pdf.error_code,
            error_params=pdf.error_params,
            created_at=pdf.created_at,
            ingested_at=pdf.ingested_at,
            conversation_count=listing.conversation_count,
        )


class PdfDetailOut(PdfOut):
    download_url: str = Field(description="Opens the PDF in a browser until it expires.")
    download_url_expires_at: datetime

    @classmethod
    def of_detail(cls, detail: PdfDetail) -> Self:
        return cls(
            **PdfOut.of(detail).model_dump(),
            download_url=detail.download_url,
            download_url_expires_at=detail.download_url_expires_at,
        )


class PdfPage(BaseModel):
    items: list[PdfOut]
    total: int
    limit: int
    offset: int
