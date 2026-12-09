"""The usage ledger: what answers and uploads consumed, whatever was deleted since."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Insert, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import UsageEvent, UsageKind


@dataclass(frozen=True, slots=True)
class UsageTotals:
    tokens: int
    cost_usd: float
    messages: int  # answers produced


def refund_ingestion_statement(pdf_id: uuid.UUID) -> Insert:
    """The statement that gives back the pages a PDF's upload charged, for an ingestion that
    did not finish. The refund is a row of its own, so the ledger is still only added to,
    and it is dated like the charge, so it comes off the same day's count.

    It refunds what the PDF still has charged, so running it again adds nothing. Both the API
    (an async session) and the worker (a sync one) execute it."""
    charged = (
        select(
            func.gen_random_uuid(),
            UsageEvent.user_id,
            UsageEvent.pdf_id,
            UsageEvent.kind,
            -func.sum(UsageEvent.pages),
            func.min(UsageEvent.created_at),
        )
        .where(UsageEvent.pdf_id == pdf_id, UsageEvent.kind == UsageKind.INGESTION)
        .group_by(UsageEvent.user_id, UsageEvent.pdf_id, UsageEvent.kind)
        .having(func.sum(UsageEvent.pages) > 0)
    )
    columns = ["id", "user_id", "pdf_id", "kind", "pages", "created_at"]
    return insert(UsageEvent).from_select(columns, charged)


class UsageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add_answer(self, user_id: uuid.UUID, *, tokens: int, cost_usd: float) -> None:
        """Joins the session's transaction, so the caller commits it together with the answer."""
        self._session.add(
            UsageEvent(
                user_id=user_id,
                kind=UsageKind.ANSWER,
                tokens=tokens,
                cost_usd=Decimal(str(cost_usd)),
            )
        )

    def add_ingestion(self, user_id: uuid.UUID, *, pdf_id: uuid.UUID, pages: int) -> None:
        """Joins the session's transaction, like `add_answer`."""
        self._session.add(
            UsageEvent(user_id=user_id, pdf_id=pdf_id, kind=UsageKind.INGESTION, pages=pages)
        )

    async def refund_ingestion(self, pdf_id: uuid.UUID) -> None:
        """Joins the session's transaction, like `add_answer`. See `refund_ingestion_statement`."""
        await self._session.execute(refund_ingestion_statement(pdf_id))

    async def pages_since(self, since: datetime, *, user_id: uuid.UUID | None = None) -> int:
        """Pages uploaded since `since`, by one user or, without `user_id`, by everyone."""
        query = select(func.coalesce(func.sum(UsageEvent.pages), 0)).where(
            UsageEvent.kind == UsageKind.INGESTION, UsageEvent.created_at >= since
        )
        if user_id is not None:
            query = query.where(UsageEvent.user_id == user_id)
        return int(await self._session.scalar(query) or 0)

    async def cost_since(self, since: datetime) -> float:
        """What every user's answers since `since` cost, in USD: the global cap's measure.
        Accounts deleted since are included."""
        total = await self._session.scalar(
            select(func.coalesce(func.sum(UsageEvent.cost_usd), 0)).where(
                UsageEvent.kind == UsageKind.ANSWER, UsageEvent.created_at >= since
            )
        )
        return float(total or 0)

    async def usage_since(self, user_id: uuid.UUID, since: datetime) -> UsageTotals:
        row = (
            await self._session.execute(
                select(
                    func.coalesce(func.sum(UsageEvent.tokens), 0),
                    func.coalesce(func.sum(UsageEvent.cost_usd), 0),
                    func.count(UsageEvent.id),
                ).where(
                    UsageEvent.user_id == user_id,
                    UsageEvent.kind == UsageKind.ANSWER,
                    UsageEvent.created_at >= since,
                )
            )
        ).one()
        return UsageTotals(tokens=int(row[0]), cost_usd=float(row[1]), messages=int(row[2]))
