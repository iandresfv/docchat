"""Thumbs on answers: the experiment's signal."""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from docchat.core.errors import InvalidField, NotFound
from docchat.db.models import Conversation, Message, MessageRole
from docchat.db.repositories.messages import MessageRepository
from docchat.db.repositories.scores import ScoreRepository
from docchat.observability.langfuse import Tracer
from docchat.observability.metrics import SCORES_TOTAL


@dataclass(frozen=True, slots=True)
class ScoreResult:
    message_id: uuid.UUID
    value: int
    comment: str | None


class ScoringService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        messages: MessageRepository,
        scores: ScoreRepository,
        tracer: Tracer | None = None,
    ) -> None:
        self._session = session
        self._messages = messages
        self._scores = scores
        self._tracer = tracer or Tracer()

    async def put(
        self, user_id: uuid.UUID, message_id: uuid.UUID, *, value: int, comment: str | None
    ) -> ScoreResult:
        message, conversation = await self._owned(user_id, message_id)
        if message.role != MessageRole.ASSISTANT:
            raise InvalidField(["path", "message_id"], "only answers can be scored")
        score = await self._scores.upsert(
            message_id=message_id,
            conversation_id=conversation.id,
            user_id=user_id,
            value=value,
            comment=comment,
        )
        await self._session.commit()
        SCORES_TOTAL.labels(
            conversation.llm, conversation.retriever, conversation.memory, str(value)
        ).inc()
        self._tracer.score(
            trace_id=message.trace_id, message_id=message_id, value=value, comment=comment
        )
        return ScoreResult(message_id, score.value, score.comment)

    async def delete(self, user_id: uuid.UUID, message_id: uuid.UUID) -> None:
        """Removing a score that does not exist is fine; the message must exist."""
        await self._owned(user_id, message_id)
        await self._scores.delete(message_id=message_id, user_id=user_id)
        await self._session.commit()
        await self._tracer.unscore(message_id)

    async def _owned(
        self, user_id: uuid.UUID, message_id: uuid.UUID
    ) -> tuple[Message, Conversation]:
        found = await self._messages.get_owned(user_id, message_id)
        if found is None:
            raise NotFound(f"Message {message_id} does not exist.")
        return found
