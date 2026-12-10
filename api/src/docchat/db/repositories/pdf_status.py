"""The worker's side of `pdfs`: the status of an ingestion. Synchronous, one short transaction
per call (the worker is not an event loop)."""

import uuid
from collections.abc import Mapping

import structlog
from sqlalchemy import func, update
from sqlalchemy.orm import Session, sessionmaker

from docchat.db.models import Pdf, PdfStatus
from docchat.db.repositories.usage import refund_ingestion_statement

logger = structlog.get_logger("docchat.worker")


class PdfStatusRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def start(self, pdf_id: uuid.UUID) -> str | None:
        """Mark the PDF as processing and return its storage key; None once it was deleted."""
        statement = (
            update(Pdf)
            .where(Pdf.id == pdf_id)
            .values(status=PdfStatus.PROCESSING, error=None, error_code=None, error_params=None)
            .returning(Pdf.storage_key)
        )
        with self._sessions.begin() as session:
            key = session.scalar(statement)
        if key is not None:
            logger.info("pdf.status", pdf_id=str(pdf_id), status=PdfStatus.PROCESSING)
        return key

    def finish(self, pdf_id: uuid.UUID, *, page_count: int, chunk_count: int) -> bool:
        """Mark the PDF ready; False when it no longer exists."""
        statement = (
            update(Pdf)
            .where(Pdf.id == pdf_id)
            .values(
                status=PdfStatus.READY,
                page_count=page_count,
                chunk_count=chunk_count,
                error=None,
                error_code=None,
                error_params=None,
                ingested_at=func.now(),
            )
            .returning(Pdf.id)
        )
        with self._sessions.begin() as session:
            found = session.scalar(statement) is not None
        if found:
            logger.info(
                "pdf.status",
                pdf_id=str(pdf_id),
                status=PdfStatus.READY,
                pages=page_count,
                chunks=chunk_count,
            )
        return found

    def fail(
        self,
        pdf_id: uuid.UUID,
        error: str,
        *,
        code: str | None = None,
        params: Mapping[str, int | str] | None = None,
    ) -> None:
        """Mark the PDF failed, with the reason and its code, and give back the pages its upload
        charged: the user is not charged for an ingestion that did not finish."""
        statement = (
            update(Pdf)
            .where(Pdf.id == pdf_id)
            .values(
                status=PdfStatus.FAILED,
                error=error,
                error_code=code,
                error_params=dict(params) if params else None,
            )
        )
        with self._sessions.begin() as session:
            session.execute(statement)
            session.execute(refund_ingestion_statement(pdf_id))
        logger.info(
            "pdf.status", pdf_id=str(pdf_id), status=PdfStatus.FAILED, error=error, code=code
        )
