"""Background work. Only ingestion is queued; chat runs in the API process."""

from typing import Protocol
from uuid import UUID


class TaskQueue(Protocol):
    def enqueue_ingestion(self, pdf_id: UUID) -> str:
        """Ask for the PDF to be ingested and return the task id at once.

        Only the id travels: the worker reads the rest from the `pdfs` row, the source of truth.
        Delivery is at least once: the ingestion may run twice, so it must be idempotent.
        """
        ...
