"""The usage ledger: what answers and uploads consumed, whatever was deleted since."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import UsageEvent, UsageKind


@dataclass(frozen=True, slots=True)
class UsageTotals:
    tokens: int
    cost_usd: float
    messages: int  # answers produced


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

    def add_ingestion(self, user_id: uuid.UUID, *, pages: int) -> None:
        """Joins the session's transaction, like `add_answer`."""
        self._session.add(UsageEvent(user_id=user_id, kind=UsageKind.INGESTION, pages=pages))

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
