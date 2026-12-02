import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Integer, Numeric, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import Conversation, Message, MessageRole, Score


@dataclass(frozen=True, slots=True)
class MessageWithScore:
    message: Message
    score: Score | None  # the viewing user's thumb on it, if any


@dataclass(frozen=True, slots=True)
class UsageTotals:
    tokens: int
    cost_usd: float
    messages: int  # answers produced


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

    async def cost_since(self, since: datetime) -> float:
        """What every user's answers since `since` cost, in USD: the global cap's measure."""
        total = await self._session.scalar(
            select(
                func.coalesce(func.sum(Message.usage["cost_usd"].astext.cast(Numeric)), 0)
            ).where(Message.role == MessageRole.ASSISTANT, Message.created_at >= since)
        )
        return float(total or 0)

    async def usage_since(self, user_id: uuid.UUID, since: datetime) -> UsageTotals:
        usage = Message.usage
        row = (
            await self._session.execute(
                select(
                    func.coalesce(
                        func.sum(
                            usage["input_tokens"].astext.cast(Integer)
                            + usage["output_tokens"].astext.cast(Integer)
                        ),
                        0,
                    ),
                    func.coalesce(func.sum(usage["cost_usd"].astext.cast(Numeric)), 0),
                    func.count(Message.id),
                )
                .join(Conversation, Conversation.id == Message.conversation_id)
                .where(
                    Conversation.user_id == user_id,
                    Message.role == MessageRole.ASSISTANT,
                    Message.created_at >= since,
                )
            )
        ).one()
        return UsageTotals(tokens=int(row[0]), cost_usd=float(row[1]), messages=int(row[2]))
