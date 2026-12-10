"""The task body and its retry policy, run eagerly with `apply()`: no broker, no worker process,
but the real status updates in Postgres."""

import uuid
from collections.abc import Callable, Sequence

import pytest
from structlog.testing import capture_logs

from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.errors import UpstreamUnavailable
from docchat.db.models import PdfStatus
from docchat.db.session import create_sync_sessions
from docchat.ports.vector_index import Chunk
from docchat.services.ingestion_service import FAILED_ON_OUR_SIDE, IngestionService
from docchat.worker.tasks import ingest_pdf as task

from .conftest import MakeIngestion, UploadedPdf, pdf_row

type MakePdf = Callable[[Sequence[str]], bytes]


class FlakyIndex(InMemoryIndex):
    """Unavailable for the first `failures` runs of the ingestion, then fine."""

    def __init__(self, failures: int) -> None:
        super().__init__()
        self.failures = failures
        self.runs = 0

    def delete_pdf(self, pdf_id: uuid.UUID) -> None:
        self.runs += 1
        if self.runs <= self.failures:
            raise UpstreamUnavailable("Pinecone is busy.")
        super().delete_pdf(pdf_id)


def use(monkeypatch: pytest.MonkeyPatch, service: IngestionService) -> None:
    monkeypatch.setattr(task, "ingestion_service", lambda: service)


def test_indexes_the_pdf_and_marks_it_ready(
    monkeypatch: pytest.MonkeyPatch,
    make_ingestion: MakeIngestion,
    uploaded_pdf: UploadedPdf,
    make_pdf: MakePdf,
    database_url: str,
) -> None:
    index = InMemoryIndex()
    use(monkeypatch, make_ingestion(index))
    pdf_id = uploaded_pdf(make_pdf(["One.", "Two."]))

    with capture_logs() as logs:
        result = task.ingest_pdf.apply(args=(str(pdf_id),))

    assert result.successful()
    assert index.count(pdf_id) == 2
    row = pdf_row(database_url, pdf_id)
    assert row is not None
    assert (row.status, row.page_count, row.chunk_count) == (PdfStatus.READY, 2, 2)
    assert row.ingested_at is not None and row.error is None
    assert [log["status"] for log in logs if log["event"] == "pdf.status"] == [
        "processing",
        "ready",
    ]


def test_retries_a_transient_failure_until_it_passes(
    monkeypatch: pytest.MonkeyPatch,
    make_ingestion: MakeIngestion,
    uploaded_pdf: UploadedPdf,
    make_pdf: MakePdf,
    database_url: str,
) -> None:
    index = FlakyIndex(failures=2)
    use(monkeypatch, make_ingestion(index))
    pdf_id = uploaded_pdf(make_pdf(["One."]))

    result = task.ingest_pdf.apply(args=(str(pdf_id),))

    assert result.successful()
    assert index.runs == 3
    row = pdf_row(database_url, pdf_id)
    assert row is not None and row.status == PdfStatus.READY


def test_gives_up_after_three_retries_and_records_the_failure(
    monkeypatch: pytest.MonkeyPatch,
    make_ingestion: MakeIngestion,
    uploaded_pdf: UploadedPdf,
    make_pdf: MakePdf,
    database_url: str,
) -> None:
    index = FlakyIndex(failures=99)
    use(monkeypatch, make_ingestion(index))
    pdf_id = uploaded_pdf(make_pdf(["One."]))

    with capture_logs() as logs:
        result = task.ingest_pdf.apply(args=(str(pdf_id),))

    assert result.failed()
    assert index.runs == 1 + task.MAX_RETRIES
    assert sum(log["event"] == "ingestion.retry" for log in logs) == task.MAX_RETRIES
    row = pdf_row(database_url, pdf_id)
    assert row is not None
    assert row.status == PdfStatus.FAILED
    assert row.error == FAILED_ON_OUR_SIDE  # the provider's message is for the log
    assert (row.error_code, row.error_params) == ("ingestion-failed", None)
    failed = [log for log in logs if log["event"] == "ingestion.failed"]
    assert [log["error"] for log in failed] == ["UpstreamUnavailable: Pinecone is busy."]


def test_a_pdf_without_text_fails_at_once_with_a_readable_reason(
    monkeypatch: pytest.MonkeyPatch,
    make_ingestion: MakeIngestion,
    uploaded_pdf: UploadedPdf,
    make_pdf: MakePdf,
    database_url: str,
) -> None:
    index = FlakyIndex(failures=0)
    use(monkeypatch, make_ingestion(index))
    pdf_id = uploaded_pdf(make_pdf(["", ""]))  # two blank pages, like a scan

    result = task.ingest_pdf.apply(args=(str(pdf_id),))

    assert result.failed()
    assert index.runs == 0  # it failed while extracting, before touching the index
    row = pdf_row(database_url, pdf_id)
    assert row is not None and row.status == PdfStatus.FAILED
    assert row.error == "The PDF has no text layer; scanned documents are not supported."
    assert row.error_code == "pdf-without-text"


def test_a_pdf_deleted_before_its_turn_is_skipped(
    monkeypatch: pytest.MonkeyPatch, make_ingestion: MakeIngestion
) -> None:
    index = InMemoryIndex()
    use(monkeypatch, make_ingestion(index))
    gone = uuid.uuid4()

    result = task.ingest_pdf.apply(args=(str(gone),))

    assert result.successful()
    assert index.count(gone) == 0


def test_a_pdf_deleted_while_indexing_leaves_no_vectors_behind(
    monkeypatch: pytest.MonkeyPatch,
    make_ingestion: MakeIngestion,
    uploaded_pdf: UploadedPdf,
    make_pdf: MakePdf,
    database_url: str,
) -> None:
    sessions = create_sync_sessions(database_url)

    class DeletedMidway(InMemoryIndex):
        """The user deletes the PDF right after its vectors are written."""

        def upsert(self, chunks: Sequence[Chunk]) -> None:
            super().upsert(chunks)
            with sessions.begin() as session:
                row = pdf_row(database_url, chunks[0].pdf_id)
                session.delete(session.merge(row))

    index = DeletedMidway()
    use(monkeypatch, make_ingestion(index))
    pdf_id = uploaded_pdf(make_pdf(["One.", "Two."]))

    result = task.ingest_pdf.apply(args=(str(pdf_id),))

    assert result.successful()
    assert index.count(pdf_id) == 0
