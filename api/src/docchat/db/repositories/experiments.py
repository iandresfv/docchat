from dataclasses import dataclass

from sqlalchemy import ColumnElement, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from docchat.db.models import Conversation, Score
from docchat.rag.components.catalog import AXES, Axis
from docchat.rag.selection import ArmStats


@dataclass(frozen=True, slots=True)
class Tally:
    scores: int
    mean: float | None  # None without scores
    up: int
    down: int


@dataclass(frozen=True, slots=True)
class CombinationTally:
    llm: str
    retriever: str
    memory: str
    conversations: int
    tally: Tally


_AXIS_COLUMNS: dict[Axis, InstrumentedAttribute[str]] = {
    "llm": Conversation.llm,
    "retriever": Conversation.retriever,
    "memory": Conversation.memory,
}
_TALLY = (
    func.count(Score.id),
    func.avg(Score.value),
    func.count(Score.id).filter(Score.value == 1),
    func.count(Score.id).filter(Score.value == -1),
)


def _included(include_pinned: bool) -> ColumnElement[bool]:
    # Pinned conversations were configured by hand, not by the policy: left out by default.
    return true() if include_pinned else Conversation.pinned.is_(False)


def _tally(scores: int, mean: object, up: int, down: int) -> Tally:
    return Tally(scores, float(mean) if mean is not None else None, up, down)  # type: ignore[arg-type]


class ExperimentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def arm_stats(self) -> dict[Axis, dict[str, ArmStats]]:
        """Per axis and arm, the scores of conversations the policy chose: its input."""
        stats: dict[Axis, dict[str, ArmStats]] = {}
        for axis in AXES:
            column = _AXIS_COLUMNS[axis]
            rows = await self._session.execute(
                select(column, func.count(Score.id), func.avg(Score.value))
                .join(Conversation, Conversation.id == Score.conversation_id)
                .where(_included(include_pinned=False))
                .group_by(column)
            )
            stats[axis] = {arm: ArmStats(count, float(mean)) for arm, count, mean in rows.all()}
        return stats

    async def combinations(self, *, include_pinned: bool) -> list[CombinationTally]:
        """Every combination of arms that has a conversation, with or without scores."""
        rows = await self._session.execute(
            select(
                Conversation.llm,
                Conversation.retriever,
                Conversation.memory,
                func.count(func.distinct(Conversation.id)),
                *_TALLY,
            )
            .outerjoin(Score, Score.conversation_id == Conversation.id)
            .where(_included(include_pinned))
            .group_by(Conversation.llm, Conversation.retriever, Conversation.memory)
            .order_by(Conversation.llm, Conversation.retriever, Conversation.memory)
        )
        return [
            CombinationTally(llm, retriever, memory, conversations, _tally(*tally))
            for llm, retriever, memory, conversations, *tally in rows.all()
        ]

    async def marginals(self, axis: Axis, *, include_pinned: bool) -> dict[str, Tally]:
        column = _AXIS_COLUMNS[axis]
        rows = await self._session.execute(
            select(column, *_TALLY)
            .outerjoin(Score, Score.conversation_id == Conversation.id)
            .where(_included(include_pinned))
            .group_by(column)
            .order_by(column)
        )
        return {arm: _tally(*tally) for arm, *tally in rows.all()}
