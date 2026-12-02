import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import Conversation, Message


@dataclass(frozen=True, slots=True)
class ConversationStats:
    conversation: Conversation
    message_count: int
    last_message_at: datetime | None


# Per conversation, in the same query as the conversations themselves.
_MESSAGE_COUNT = (
    select(func.count(Message.id))
    .where(Message.conversation_id == Conversation.id)
    .correlate(Conversation)
    .scalar_subquery()
)
_LAST_MESSAGE_AT = (
    select(func.max(Message.created_at))
    .where(Message.conversation_id == Conversation.id)
    .correlate(Conversation)
    .scalar_subquery()
)


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, conversation: Conversation) -> Conversation:
        self._session.add(conversation)
        await self._session.flush()
        return conversation

    async def get_owned(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> ConversationStats | None:
        row = (
            await self._session.execute(
                select(Conversation, _MESSAGE_COUNT, _LAST_MESSAGE_AT).where(
                    Conversation.id == conversation_id, Conversation.user_id == user_id
                )
            )
        ).first()
        return ConversationStats(*row) if row else None

    async def for_pdf(self, user_id: uuid.UUID, pdf_id: uuid.UUID) -> list[ConversationStats]:
        rows = await self._session.execute(
            select(Conversation, _MESSAGE_COUNT, _LAST_MESSAGE_AT)
            .where(Conversation.pdf_id == pdf_id, Conversation.user_id == user_id)
            .order_by(Conversation.created_at.desc(), Conversation.id)
        )
        return [ConversationStats(*row) for row in rows.all()]

    async def count_for_pdf(self, pdf_id: uuid.UUID) -> int:
        count = await self._session.scalar(
            select(func.count(Conversation.id)).where(Conversation.pdf_id == pdf_id)
        )
        return count or 0

    async def save_summary(self, conversation_id: uuid.UUID, text: str, upto_seq: int) -> None:
        await self._session.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(summary=text, summary_upto_seq=upto_seq)
        )

    async def delete(self, conversation: Conversation) -> None:
        await self._session.delete(conversation)  # messages and scores cascade in Postgres
        await self._session.flush()
