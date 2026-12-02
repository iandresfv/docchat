"""`CeleryQueue` → broker → worker → `ingest_pdf` → Postgres, all in this process.

Kombu's in-memory transport stands in for Redis and a worker runs in a thread, so the message
takes the real path: the task is found by name and its argument survives JSON.
"""

import time
from collections.abc import Callable, Sequence

import pytest
from celery.contrib.testing.worker import start_worker

from docchat.adapters.queue.celery_queue import CeleryQueue
from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.db.models import PdfStatus
from docchat.worker.celery_app import celery_app
from docchat.worker.tasks import ingest_pdf as task

from .conftest import MakeIngestion, UploadedPdf, pdf_row


def test_a_queued_pdf_is_indexed_by_the_worker_and_marked_ready(
    monkeypatch: pytest.MonkeyPatch,
    make_ingestion: MakeIngestion,
    uploaded_pdf: UploadedPdf,
    make_pdf: Callable[[Sequence[str]], bytes],
    database_url: str,
) -> None:
    index = InMemoryIndex()
    service = make_ingestion(index)
    monkeypatch.setattr(task, "ingestion_service", lambda: service)
    monkeypatch.setitem(celery_app.conf, "broker_url", "memory://")
    monkeypatch.setitem(celery_app.conf, "broker_transport_options", {"polling_interval": 0.01})
    pdf_id = uploaded_pdf(make_pdf(["One.", "Two.", "Three."]))

    def status() -> PdfStatus | None:
        row = pdf_row(database_url, pdf_id)
        return row.status if row else None

    # Leaving the block stops the worker, which takes about 4 s: its loop waits 2 s per cycle.
    with start_worker(celery_app, perform_ping_check=False, loglevel="WARNING"):
        task_id = CeleryQueue(celery_app).enqueue_ingestion(pdf_id)
        deadline = time.monotonic() + 10
        while status() != PdfStatus.READY and time.monotonic() < deadline:
            time.sleep(0.05)

    assert task_id
    assert status() == PdfStatus.READY
    assert index.count(pdf_id) == 3
