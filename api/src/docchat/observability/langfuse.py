"""LLM traces in Langfuse: one trace per answer, grouped into a session per
conversation and tagged with the conversation's arms.

Optional: with `LANGFUSE_ENABLED=false` or no keys, every call here is a no-op, so tests and a
keyless setup run unchanged. Spans are exported in the background by the SDK; nothing on the
request path waits for Langfuse.
"""

import asyncio
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field

import structlog
from langchain_core.callbacks import BaseCallbackHandler
from langfuse import Langfuse, propagate_attributes
from langfuse.langchain import CallbackHandler

from docchat import __version__
from docchat.core.settings import Settings

logger = structlog.get_logger(__name__)

THUMBS_SCORE = "thumbs"


@dataclass(frozen=True, slots=True)
class TurnTrace:
    trace_id: str
    user_id: uuid.UUID
    conversation_id: uuid.UUID
    arms: Mapping[str, str]  # {"llm": …, "retriever": …, "memory": …}
    metadata: Mapping[str, str] = field(default_factory=dict)


class Tracer:
    def __init__(self, client: Langfuse | None = None, public_key: str | None = None) -> None:
        self._client = client
        self._public_key = public_key

    @classmethod
    def from_settings(cls, settings: Settings) -> "Tracer":
        secret = settings.langfuse_secret_key
        if not (settings.langfuse_enabled and settings.langfuse_public_key and secret):
            return cls()
        client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=secret.get_secret_value(),
            base_url=settings.langfuse_base_url,
            environment=settings.app_env,
            release=__version__,
        )
        return cls(client, settings.langfuse_public_key)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def trace_id(self, answer_id: uuid.UUID) -> str | None:
        """Derived from the answer's id, so the trace is found from the message and back."""
        return Langfuse.create_trace_id(seed=str(answer_id)) if self.enabled else None

    @contextmanager
    def turn(self, trace: TurnTrace | None) -> Iterator[list[BaseCallbackHandler]]:
        """The callbacks to pass to the graph run; attributes reach every span inside."""
        if self._client is None or trace is None:
            yield []
            return
        arms = dict(trace.arms)
        with propagate_attributes(
            user_id=str(trace.user_id),
            session_id=str(trace.conversation_id),
            tags=[f"{axis}:{arm}" for axis, arm in arms.items()],
            metadata={**arms, **trace.metadata},
            trace_name="chat-turn",
        ):
            yield [
                CallbackHandler(
                    public_key=self._public_key, trace_context={"trace_id": trace.trace_id}
                )
            ]

    def score(
        self, *, trace_id: str | None, message_id: uuid.UUID, value: int, comment: str | None
    ) -> None:
        """Mirror a thumb onto the answer's trace. The score id is fixed per message, so a
        changed thumb replaces the earlier one."""
        if self._client is None or trace_id is None:
            return
        self._client.create_score(
            name=THUMBS_SCORE,
            value=float(value),
            trace_id=trace_id,
            score_id=_score_id(message_id),
            data_type="NUMERIC",
            comment=comment,
        )

    def evaluate(self, *, trace_id: str | None, name: str, value: float, comment: str) -> None:
        if self._client is not None and trace_id is not None:
            self._client.create_score(
                name=name, value=value, trace_id=trace_id, data_type="NUMERIC", comment=comment
            )

    def flush(self) -> None:
        if self._client is not None:
            self._client.flush()

    async def unscore(self, message_id: uuid.UUID) -> None:
        """Best effort: a Langfuse outage never fails removing a thumb."""
        if self._client is None:
            return
        try:
            await self._client.async_api.scores.delete(_score_id(message_id))
        except Exception as exc:
            logger.warning("langfuse.unscore_failed", error=f"{type(exc).__name__}: {exc}")

    async def aclose(self) -> None:
        """Export what is still buffered; called at shutdown."""
        if self._client is not None:
            await asyncio.to_thread(self._client.shutdown)


def _score_id(message_id: uuid.UUID) -> str:
    return f"{THUMBS_SCORE}-{message_id}"
