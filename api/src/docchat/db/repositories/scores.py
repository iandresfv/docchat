import uuid

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import Score


class ScoreRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert(
        self,
        *,
        message_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        value: int,
        comment: str | None,
    ) -> Score:
        """One score per user and message: a second thumb replaces the first, in one atomic
        INSERT … ON CONFLICT DO UPDATE (no read-then-write race)."""
        statement = (
            insert(Score)
            .values(
                id=uuid.uuid4(),
                message_id=message_id,
                conversation_id=conversation_id,
                user_id=user_id,
                value=value,
                comment=comment,
            )
            .on_conflict_do_update(
                index_elements=[Score.message_id, Score.user_id],
                set_={"value": value, "comment": comment},
            )
            .returning(Score)
        )
        score = await self._session.scalar(statement)
        assert score is not None
        return score

    async def delete(self, *, message_id: uuid.UUID, user_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(Score).where(Score.message_id == message_id, Score.user_id == user_id)
        )
