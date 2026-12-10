import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import PurePath
from typing import BinaryIO

import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from docchat.core.errors import (
    BudgetExceeded,
    Conflict,
    ErrorCode,
    NotFound,
    PayloadTooLarge,
    PdfTooLarge,
    UnsupportedMediaType,
    UpstreamUnavailable,
)
from docchat.core.settings import Settings
from docchat.db.models import Pdf, PdfStatus
from docchat.db.repositories.pdfs import PdfRepository
from docchat.db.repositories.usage import UsageRepository
from docchat.ports.object_storage import ObjectStorage
from docchat.ports.pdf_extractor import PdfExtractor
from docchat.ports.task_queue import TaskQueue
from docchat.ports.vector_index import VectorIndex

logger = structlog.get_logger("docchat.pdfs")

PDF_MAGIC = b"%PDF-"
MAX_NAME_LENGTH = 255


@dataclass(frozen=True, slots=True)
class PdfListing:
    pdf: Pdf
    conversation_count: int


@dataclass(frozen=True, slots=True)
class PdfDetail:
    pdf: Pdf
    conversation_count: int
    download_url: str
    download_url_expires_at: datetime


class PdfService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        pdfs: PdfRepository,
        usage: UsageRepository,
        storage: ObjectStorage,
        extractor: PdfExtractor,
        queue: TaskQueue,
        index: VectorIndex,
        settings: Settings,
    ) -> None:
        self._session = session
        self._pdfs = pdfs
        self._usage = usage
        self._storage = storage
        self._extractor = extractor
        self._queue = queue
        self._index = index
        self._settings = settings

    async def upload(
        self, user_id: uuid.UUID, *, filename: str, file: BinaryIO, size: int
    ) -> PdfListing:
        """Validate, store, record as pending and queue. The PDF is returned before any of the
        slow work: the client polls its status."""
        if size > self._settings.max_upload_bytes:
            raise PayloadTooLarge(
                f"The file has {size} bytes; the limit is {self._settings.max_upload_bytes}.",
                code=ErrorCode.FILE_TOO_LARGE,
                params={"limit": self._settings.max_upload_bytes},
            )
        # The first bytes, not the declared content type: a client can claim anything.
        if file.read(len(PDF_MAGIC)) != PDF_MAGIC:
            raise UnsupportedMediaType("The file is not a PDF.", code=ErrorCode.NOT_A_PDF)
        file.seek(0)
        # pypdf parses the cross-reference table: CPU work, off the event loop.
        pages = await run_in_threadpool(self._extractor.count_pages, file)
        if pages > self._settings.max_pdf_pages:
            raise PdfTooLarge(pages, self._settings.max_pdf_pages)
        file.seek(0)
        await self._admit(user_id, pages=pages, size=size)

        pdf_id = uuid.uuid4()
        key = f"pdfs/{user_id}/{pdf_id}.pdf"
        await run_in_threadpool(
            self._storage.put, key, file, content_type="application/pdf", size=size
        )
        pdf = await self._pdfs.add(
            Pdf(
                id=pdf_id,
                user_id=user_id,
                name=_clean_name(filename),
                storage_key=key,
                size_bytes=size,
                status=PdfStatus.PENDING,
            )
        )
        self._usage.add_ingestion(user_id, pdf_id=pdf_id, pages=pages)
        # Committed before queueing: the worker may pick the task up at once, and must find
        # the row.
        await self._session.commit()
        try:
            task_id = await run_in_threadpool(self._queue.enqueue_ingestion, pdf_id)
        except UpstreamUnavailable:
            # Nothing would ever ingest it: undo, give the pages back, and let the client retry
            # the upload.
            await self._usage.refund_ingestion(pdf_id)
            await self._pdfs.delete(pdf)
            await self._session.commit()
            await run_in_threadpool(self._storage.delete, key)
            raise
        logger.info("pdf.uploaded", pdf_id=str(pdf_id), pages=pages, size=size, task_id=task_id)
        return PdfListing(pdf, conversation_count=0)

    async def list(
        self, user_id: uuid.UUID, *, limit: int, offset: int, status: PdfStatus | None
    ) -> tuple[list[PdfListing], int]:
        rows, total = await self._pdfs.page(user_id, limit=limit, offset=offset, status=status)
        return [PdfListing(pdf, count) for pdf, count in rows], total

    async def get(self, user_id: uuid.UUID, pdf_id: uuid.UUID) -> PdfDetail:
        pdf = await self._owned(user_id, pdf_id)
        ttl = self._settings.s3_presign_ttl_seconds
        # A signature computed locally: no request to the store.
        url = self._storage.presigned_url(pdf.storage_key, ttl_seconds=ttl, filename=pdf.name)
        return PdfDetail(
            pdf,
            conversation_count=await self._pdfs.conversation_count(pdf_id),
            download_url=url,
            download_url_expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
        )

    async def delete(self, user_id: uuid.UUID, pdf_id: uuid.UUID) -> None:
        """Vectors, then the stored file, then the rows (conversations go with them). In that
        order, a failure halfway leaves the PDF listed, and deleting it again finishes the job,
        instead of leaving vectors or files no row points to."""
        pdf = await self._owned(user_id, pdf_id)
        await run_in_threadpool(self._index.delete_pdf, pdf_id)
        await run_in_threadpool(self._storage.delete, pdf.storage_key)
        await self._pdfs.delete(pdf)
        await self._session.commit()
        logger.info("pdf.deleted", pdf_id=str(pdf_id))

    async def _admit(self, user_id: uuid.UUID, *, pages: int, size: int) -> None:
        """Raises `Conflict` past the user's storage, and `BudgetExceeded` past the pages the
        user, or everyone, may upload today. Pages count when accepted, so deleting a PDF gives
        none back: its embeddings were paid for. An ingestion that fails gives them back."""
        settings = self._settings
        stored = await self._pdfs.stored_bytes(user_id)
        if stored + size > settings.user_storage_bytes:
            raise Conflict(
                f"Your documents take {_megabytes(stored)} of your "
                f"{_megabytes(settings.user_storage_bytes)}: delete some to upload this one.",
                code=ErrorCode.STORAGE_FULL,
                params={"used": stored, "limit": settings.user_storage_bytes},
            )
        now = datetime.now(UTC)
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        retry_after = int((day + timedelta(days=1) - now).total_seconds()) + 1
        mine = await self._usage.pages_since(day, user_id=user_id)
        if mine + pages > settings.user_daily_pages:
            raise BudgetExceeded(
                f"You have uploaded {mine} of today's {settings.user_daily_pages} pages: "
                "this one would pass the limit. Come back after midnight UTC.",
                retry_after=retry_after,
                code=ErrorCode.DAILY_PAGES_SPENT,
                params={"used": mine, "limit": settings.user_daily_pages},
            )
        cap = settings.global_daily_pages
        if cap and await self._usage.pages_since(day) + pages > cap:
            raise BudgetExceeded(
                "This deployment has indexed all the pages it can today: uploads resume after "
                "midnight UTC.",
                retry_after=retry_after,
                code=ErrorCode.DEPLOYMENT_PAGES_SPENT,
            )

    async def _owned(self, user_id: uuid.UUID, pdf_id: uuid.UUID) -> Pdf:
        pdf = await self._pdfs.get_owned(user_id, pdf_id)
        if pdf is None:
            raise NotFound(f"PDF {pdf_id} does not exist.")
        return pdf


def _megabytes(size: int) -> str:
    return f"{size / 1024 / 1024:.0f} MB"


def _clean_name(filename: str) -> str:
    """The file's own name, without any directory a browser or client may have sent."""
    name = PurePath(filename.replace("\\", "/")).name.strip() or "document.pdf"
    return name[:MAX_NAME_LENGTH]
