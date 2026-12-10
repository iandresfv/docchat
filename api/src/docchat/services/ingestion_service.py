"""Ingest one stored PDF: extract → chunk → embed → upsert."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from itertools import batched
from uuid import UUID

import structlog
from langchain_core.embeddings import Embeddings

from docchat.core.errors import (
    ErrorCode,
    Params,
    PdfTooLarge,
    PdfUnreadable,
    UpstreamUnavailable,
    describe_error,
)
from docchat.core.settings import Settings
from docchat.db.repositories.pdf_status import PdfStatusRepository
from docchat.observability.metrics import INGESTION_SECONDS, INGESTION_TOTAL
from docchat.ports.object_storage import ObjectStorage
from docchat.ports.pdf_extractor import PdfExtractor
from docchat.ports.vector_index import Chunk, VectorIndex
from docchat.rag.chunking import chunk_pages

logger = structlog.get_logger("docchat.ingestion")

BATCH_SIZE = 100
# Pinecone is eventually consistent: wait this long for every chunk to be searchable.
CONSISTENCY_TIMEOUT_SECONDS = 10.0
POLL_INTERVAL_SECONDS = 0.5


FAILED_ON_OUR_SIDE = (
    "This PDF could not be indexed because of a problem on our side, not with the file. "
    "Delete it and upload it again in a few minutes: this attempt did not count towards your "
    "daily pages."
)


@dataclass(frozen=True, slots=True)
class FailureReason:
    """Why a PDF failed: the message, and its code and numbers for a client to word it."""

    text: str
    code: ErrorCode | None = None
    params: Params | None = None


def failure_reason(exc: BaseException) -> FailureReason:
    """What the library shows under a PDF that failed. A file that cannot be indexed says why,
    in words this app wrote. Any other failure is the deployment's, and a provider's message
    (a rate limit, a missing payment method) means nothing to the user: it stays in the log."""
    if isinstance(exc, PdfUnreadable | PdfTooLarge) and exc.detail:
        return FailureReason(exc.detail, exc.code, exc.params)
    return FailureReason(FAILED_ON_OUR_SIDE, ErrorCode.INGESTION_FAILED)


@dataclass(frozen=True, slots=True)
class IngestionResult:
    pdf_id: UUID
    page_count: int
    chunk_count: int


class IngestionService:
    def __init__(
        self,
        *,
        storage: ObjectStorage,
        extractor: PdfExtractor,
        embeddings: Embeddings,
        index: VectorIndex,
        settings: Settings,
        statuses: PdfStatusRepository | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._storage = storage
        self._extractor = extractor
        self._embeddings = embeddings
        self._index = index
        self._settings = settings
        self._statuses = statuses
        self._sleep = sleep
        self._clock = clock

    def ingest(self, pdf_id: UUID) -> IngestionResult | None:
        """Ingest an uploaded PDF and record its status in `pdfs`: what the worker runs.

        None when the PDF was deleted before or during the ingestion. Raises whatever `run`
        raises; the caller decides between a retry and `fail`.
        """
        statuses = self._require_statuses()
        key = statuses.start(pdf_id)
        if key is None:
            logger.info("ingestion.skipped", pdf_id=str(pdf_id), reason="deleted")
            return None
        with INGESTION_SECONDS.time():
            result = self.run(pdf_id, key)
        INGESTION_TOTAL.labels("ready").inc()
        if not statuses.finish(
            pdf_id, page_count=result.page_count, chunk_count=result.chunk_count
        ):
            # Deleted while it was being indexed: the delete removed the vectors that existed
            # then, not the ones written since.
            self._index.delete_pdf(pdf_id)
            logger.info("ingestion.discarded", pdf_id=str(pdf_id), reason="deleted")
            return None
        return result

    def fail(self, pdf_id: UUID, exc: BaseException) -> None:
        """Record why the ingestion gave up: the user reads `failure_reason`, the log keeps the
        exception."""
        INGESTION_TOTAL.labels("failed").inc()
        logger.warning("ingestion.failed", pdf_id=str(pdf_id), error=describe_error(exc))
        reason = failure_reason(exc)
        self._require_statuses().fail(pdf_id, reason.text, code=reason.code, params=reason.params)

    def run(self, pdf_id: UUID, key: str) -> IngestionResult:
        """Index the PDF stored under `key`. Running it again replaces the previous result."""
        log = logger.bind(pdf_id=str(pdf_id))
        with self._storage.open(key) as file:
            pages = self._extractor.extract(file, max_pages=self._settings.max_pdf_pages)
        chunks = chunk_pages(
            pdf_id, pages, size=self._settings.chunk_size, overlap=self._settings.chunk_overlap
        )
        log.info("ingestion.chunked", pages=len(pages), chunks=len(chunks))

        # Old vectors go first, so a shorter new version leaves none behind.
        self._index.delete_pdf(pdf_id)
        for batch in batched(chunks, BATCH_SIZE, strict=False):
            vectors = self._embeddings.embed_documents([chunk.text for chunk in batch])
            self._index.upsert(
                [
                    Chunk(c.id, pdf_id, c.page, c.ordinal, c.text, vector)
                    for c, vector in zip(batch, vectors, strict=True)
                ]
            )
        self._wait_until_searchable(pdf_id, expected=len(chunks))
        log.info("ingestion.done", chunks=len(chunks))
        return IngestionResult(pdf_id, len(pages), len(chunks))

    def _require_statuses(self) -> PdfStatusRepository:
        if self._statuses is None:
            raise RuntimeError("IngestionService needs a PdfStatusRepository to record statuses")
        return self._statuses

    def _wait_until_searchable(self, pdf_id: UUID, *, expected: int) -> None:
        deadline = self._clock() + CONSISTENCY_TIMEOUT_SECONDS
        while (count := self._index.count(pdf_id)) != expected:
            if self._clock() >= deadline:
                raise UpstreamUnavailable(
                    f"The vector index shows {count} of {expected} chunks after "
                    f"{CONSISTENCY_TIMEOUT_SECONDS:g} s."
                )
            self._sleep(POLL_INTERVAL_SECONDS)
