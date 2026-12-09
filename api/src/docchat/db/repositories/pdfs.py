import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import Conversation, Pdf, PdfStatus

# How many conversations a PDF has, computed per row in the same query.
_CONVERSATION_COUNT = (
    select(func.count(Conversation.id))
    .where(Conversation.pdf_id == Pdf.id)
    .correlate(Pdf)
    .scalar_subquery()
)


class PdfRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, pdf: Pdf) -> Pdf:
        self._session.add(pdf)
        await self._session.flush()
        return pdf

    async def stored_bytes(self, user_id: uuid.UUID) -> int:
        total = await self._session.scalar(
            select(func.coalesce(func.sum(Pdf.size_bytes), 0)).where(Pdf.user_id == user_id)
        )
        return int(total or 0)

    async def all_owned(self, user_id: uuid.UUID) -> list[Pdf]:
        return list(await self._session.scalars(select(Pdf).where(Pdf.user_id == user_id)))

    async def get_owned(self, user_id: uuid.UUID, pdf_id: uuid.UUID) -> Pdf | None:
        """The PDF if it exists and belongs to the user. Another user's PDF is None, the same as
        a missing one: its existence is not revealed."""
        return await self._session.scalar(
            select(Pdf).where(Pdf.id == pdf_id, Pdf.user_id == user_id)
        )

    async def page(
        self, user_id: uuid.UUID, *, limit: int, offset: int, status: PdfStatus | None
    ) -> tuple[list[tuple[Pdf, int]], int]:
        """One page of the user's PDFs, newest first, each with its conversation count, and the
        total across all pages."""
        mine = select(Pdf).where(Pdf.user_id == user_id)
        if status is not None:
            mine = mine.where(Pdf.status == status)
        total = await self._session.scalar(select(func.count()).select_from(mine.subquery()))
        rows = await self._session.execute(
            mine.add_columns(_CONVERSATION_COUNT)
            .order_by(Pdf.created_at.desc(), Pdf.id)
            .limit(limit)
            .offset(offset)
        )
        return [(pdf, count) for pdf, count in rows.all()], total or 0

    async def conversation_count(self, pdf_id: uuid.UUID) -> int:
        count = await self._session.scalar(
            select(func.count(Conversation.id)).where(Conversation.pdf_id == pdf_id)
        )
        return count or 0

    async def delete(self, pdf: Pdf) -> None:
        # Postgres cascades to conversations, messages, scores and chunks (ON DELETE CASCADE).
        await self._session.delete(pdf)
        await self._session.flush()
