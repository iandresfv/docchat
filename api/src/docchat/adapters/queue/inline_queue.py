"""`TaskQueue` without a broker: the ingestion runs at once, in the caller. For tests and
`docchat ingest --inline`."""

from collections.abc import Callable
from uuid import UUID, uuid4


class InlineQueue:
    def __init__(
        self, ingest: Callable[[UUID], object], fail: Callable[[UUID, BaseException], object]
    ) -> None:
        self._ingest = ingest
        self._fail = fail

    def enqueue_ingestion(self, pdf_id: UUID) -> str:
        # The same contract as a real queue: a failed ingestion is recorded, not raised at the
        # caller, whose part (queueing) succeeded.
        try:
            self._ingest(pdf_id)
        except Exception as exc:
            self._fail(pdf_id, exc)
        return f"inline-{uuid4()}"
