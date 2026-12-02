"""How the arms compare: scores per combination and per arm."""

from dataclasses import dataclass
from datetime import UTC, datetime

from docchat.db.repositories.experiments import CombinationTally, ExperimentRepository, Tally
from docchat.rag.components.catalog import AXES, Axis


@dataclass(frozen=True, slots=True)
class ExperimentSummary:
    combinations: list[CombinationTally]
    marginals: dict[Axis, dict[str, Tally]]
    generated_at: datetime


class ExperimentsService:
    def __init__(self, *, experiments: ExperimentRepository) -> None:
        self._experiments = experiments

    async def summary(self, *, include_pinned: bool) -> ExperimentSummary:
        """Across every user: the experiment is the product's, not one person's."""
        return ExperimentSummary(
            combinations=await self._experiments.combinations(include_pinned=include_pinned),
            marginals={
                axis: await self._experiments.marginals(axis, include_pinned=include_pinned)
                for axis in AXES
            },
            generated_at=datetime.now(UTC),
        )
