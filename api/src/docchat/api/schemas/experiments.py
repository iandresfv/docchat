from datetime import datetime

from pydantic import BaseModel, Field


class ArmOut(BaseModel):
    id: str
    description: str
    enabled: bool


class ComponentCatalog(BaseModel):
    llm: list[ArmOut]
    retriever: list[ArmOut]
    memory: list[ArmOut]


class TallyFields(BaseModel):
    scores: int
    mean: float | None = Field(description="Mean of the thumbs, in [-1, 1]; null without scores.")
    up: int
    down: int


class CombinationStats(TallyFields):
    llm: str
    retriever: str
    memory: str
    conversations: int


class MarginalStats(TallyFields):
    arm: str


class Marginals(BaseModel):
    llm: list[MarginalStats]
    retriever: list[MarginalStats]
    memory: list[MarginalStats]


class ExperimentSummaryOut(BaseModel):
    combinations: list[CombinationStats]
    marginals: Marginals
    generated_at: datetime
