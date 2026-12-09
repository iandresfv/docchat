import uuid
from dataclasses import dataclass

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import Conversation, Message, Score


@dataclass(frozen=True, slots=True)
class MessageWithScore:
    message: Message
    score: Score | None  # the viewing user's thumb on it, if any


class MessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def in_conversation(
        self, conversation_id: uuid.UUID, *, viewer_id: uuid.UUID
    ) -> list[MessageWithScore]:
        rows = await self._session.execute(
            select(Message, Score)
            .outerjoin(Score, and_(Score.message_id == Message.id, Score.user_id == viewer_id))
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.seq)
        )
        return [MessageWithScore(message, score) for message, score in rows.all()]

    async def get_owned(
        self, user_id: uuid.UUID, message_id: uuid.UUID
    ) -> tuple[Message, Conversation] | None:
        row = (
            await self._session.execute(
                select(Message, Conversation)
                .join(Conversation, Conversation.id == Message.conversation_id)
                .where(Message.id == message_id, Conversation.user_id == user_id)
            )
        ).first()
        return (row[0], row[1]) if row else None

    async def history(self, conversation_id: uuid.UUID, *, before_seq: int) -> list[Message]:
        rows = await self._session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.seq < before_seq)
            .order_by(Message.seq)
        )
        return list(rows)

    async def count(self, conversation_id: uuid.UUID) -> int:
        count = await self._session.scalar(
            select(func.count(Message.id)).where(Message.conversation_id == conversation_id)
        )
        return count or 0

    async def next_seq(self, conversation_id: uuid.UUID) -> int:
        last = await self._session.scalar(
            select(func.max(Message.seq)).where(Message.conversation_id == conversation_id)
        )
        return (last or 0) + 1

    async def add(self, message: Message) -> Message:
        """Raises `IntegrityError` when the (conversation, seq) pair is taken: another request
        added a message to the conversation first."""
        self._session.add(message)
        await self._session.flush()
        return message

    async def delete(self, message: Message) -> None:
        await self._session.delete(message)
        await self._session.flush()
