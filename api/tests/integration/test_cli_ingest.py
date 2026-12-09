import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from sqlalchemy import select
from typer.testing import CliRunner

from docchat import cli
from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.settings import Settings
from docchat.db.models import Pdf, PdfStatus, User
from docchat.db.session import create_sync_sessions

from .conftest import MakeIngestion

runner = CliRunner()


class RecordingQueue:
    def __init__(self) -> None:
        self.queued: list[uuid.UUID] = []

    def enqueue_ingestion(self, pdf_id: uuid.UUID) -> str:
        self.queued.append(pdf_id)
        return "task-1"


@pytest.fixture
def account(worker_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(cli, "get_settings", lambda: worker_settings)
    monkeypatch.setattr(cli, "build_vector_index", lambda _: InMemoryIndex())
    with create_sync_sessions(worker_settings.database_url).begin() as session:
        session.add(User(email="ana@example.com", password_hash="unused"))
    return "ana@example.com"


@pytest.fixture
def pdf_file(tmp_path: Path, make_pdf: Callable[[Sequence[str]], bytes]) -> Path:
    path = tmp_path / "Report.pdf"
    path.write_bytes(make_pdf(["First.", "Second."]))
    return path


def pdfs(worker_settings: Settings) -> list[Pdf]:
    with create_sync_sessions(worker_settings.database_url)() as session:
        return list(session.scalars(select(Pdf)))


def test_ingest_uploads_for_the_account_and_queues_it(
    account: str, pdf_file: Path, worker_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = RecordingQueue()
    monkeypatch.setattr(cli, "build_task_queue", lambda _: queue)

    result = runner.invoke(cli.app, ["ingest", str(pdf_file), "--email", account])

    assert result.exit_code == 0, result.output
    [pdf] = pdfs(worker_settings)
    assert (pdf.name, pdf.status) == ("Report.pdf", PdfStatus.PENDING)
    assert queue.queued == [pdf.id]
    assert f"pdf_id  {pdf.id}\nstatus  pending\nqueued" in result.output


def test_ingest_inline_indexes_it_here(
    account: str,
    pdf_file: Path,
    monkeypatch: pytest.MonkeyPatch,
    make_ingestion: MakeIngestion,
) -> None:
    monkeypatch.setattr(cli, "build_ingestion_service", lambda _: make_ingestion(InMemoryIndex()))

    result = runner.invoke(cli.app, ["ingest", str(pdf_file), "--email", account, "--inline"])

    assert result.exit_code == 0, result.output
    assert "status  ready\npages   2\nchunks  2" in result.output


def test_ingest_for_an_unknown_account_is_one_line(account: str, pdf_file: Path) -> None:
    result = runner.invoke(cli.app, ["ingest", str(pdf_file), "--email", "bob@example.com"])

    assert result.exit_code == 1
    assert "No account for bob@example.com" in result.output
    assert "Traceback" not in result.output


def test_an_unreachable_queue_is_one_line_and_leaves_nothing_behind(
    account: str, pdf_file: Path, worker_settings: Settings
) -> None:
    # Port 9 (discard) has no Redis behind it on any machine that runs the tests.
    worker_settings.celery_broker_url = "redis://127.0.0.1:9/1"

    result = runner.invoke(cli.app, ["ingest", str(pdf_file), "--email", account])

    assert result.exit_code == 1
    assert "Uploads are paused for a moment" in result.output
    assert pdfs(worker_settings) == []


def test_reingest_queues_an_existing_pdf_again(
    account: str, pdf_file: Path, worker_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = RecordingQueue()
    monkeypatch.setattr(cli, "build_task_queue", lambda _: queue)
    runner.invoke(cli.app, ["ingest", str(pdf_file), "--email", account])
    [pdf] = pdfs(worker_settings)

    result = runner.invoke(cli.app, ["reingest", str(pdf.id)])

    assert result.exit_code == 0, result.output
    assert queue.queued == [pdf.id, pdf.id]
