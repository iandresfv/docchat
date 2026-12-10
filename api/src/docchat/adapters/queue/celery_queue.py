from uuid import UUID

import structlog
from celery import Celery
from kombu.exceptions import OperationalError

from docchat.core.errors import ErrorCode, UpstreamUnavailable, describe_error
from docchat.worker.celery_app import INGEST_PDF_TASK

logger = structlog.get_logger("docchat.queue")


class CeleryQueue:
    def __init__(self, app: Celery) -> None:
        self._app = app

    def enqueue_ingestion(self, pdf_id: UUID) -> str:
        # Sent by name, so the sender never imports the task's code. Arguments travel as JSON,
        # which has no UUID type.
        try:
            result = self._app.send_task(INGEST_PDF_TASK, args=[str(pdf_id)])
        except OperationalError as exc:
            # The broker's own message is for the log; the client gets the API's.
            logger.warning("queue.unreachable", error=describe_error(exc))
            raise UpstreamUnavailable(
                "Uploads are paused for a moment: try again in a few minutes.",
                code=ErrorCode.UPLOADS_PAUSED,
            ) from exc
        return result.id
