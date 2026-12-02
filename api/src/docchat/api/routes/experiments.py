from fastapi import APIRouter

from docchat.api.deps import CurrentUserId, ExperimentsServiceDep, SettingsDep
from docchat.api.schemas.experiments import (
    ArmOut,
    CombinationStats,
    ComponentCatalog,
    ExperimentSummaryOut,
    Marginals,
    MarginalStats,
)
from docchat.db.repositories.experiments import Tally
from docchat.rag.components.catalog import AXES, CATALOG

router = APIRouter(prefix="/experiments", tags=["experiments"])


@router.get("/components")
async def components(_: CurrentUserId, settings: SettingsDep) -> ComponentCatalog:
    """Every arm per axis, and whether new conversations may get it (`*_ARMS`)."""
    arms = {
        axis: [
            ArmOut(id=arm.id, description=arm.description, enabled=arm.id in enabled)
            for arm in CATALOG[axis]
        ]
        for axis in AXES
        for enabled in [set(getattr(settings, f"{axis}_arms"))]
    }
    return ComponentCatalog(**arms)


@router.get("/summary")
async def summary(
    _: CurrentUserId, experiments: ExperimentsServiceDep, include_pinned: bool = False
) -> ExperimentSummaryOut:
    """Scores per combination of arms and per arm, across every user. Conversations whose arms
    were chosen by hand (pinned) are left out unless `include_pinned`."""
    result = await experiments.summary(include_pinned=include_pinned)
    return ExperimentSummaryOut(
        combinations=[
            CombinationStats(
                llm=c.llm,
                retriever=c.retriever,
                memory=c.memory,
                conversations=c.conversations,
                **_fields(c.tally),
            )
            for c in result.combinations
        ],
        marginals=Marginals(
            **{
                axis: [MarginalStats(arm=arm, **_fields(t)) for arm, t in tallies.items()]
                for axis, tallies in result.marginals.items()
            }
        ),
        generated_at=result.generated_at,
    )


def _fields(tally: Tally) -> dict[str, int | float | None]:
    mean = round(tally.mean, 4) if tally.mean is not None else None
    return {"scores": tally.scores, "mean": mean, "up": tally.up, "down": tally.down}
