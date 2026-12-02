"""The experiment arms: every option on each axis a conversation can be configured with.

A conversation fixes one arm per axis (LLM, retriever, memory) when it is created, and the
experiment summary compares them. This module only names and describes the arms;
`registry.py` builds the LangChain objects behind them, and the `*_ARMS` settings choose which
are enabled.
"""

from dataclasses import dataclass
from typing import Literal

type Axis = Literal["llm", "retriever", "memory"]
AXES: tuple[Axis, ...] = ("llm", "retriever", "memory")


@dataclass(frozen=True, slots=True)
class Arm:
    id: str
    description: str


CATALOG: dict[Axis, tuple[Arm, ...]] = {
    "llm": (
        Arm("haiku-5-5", "Claude Haiku 5.5, low effort, no extended thinking (default)"),
        Arm("haiku-4-5", "Claude Haiku 4.5, the previous generation; 10x pricier"),
        Arm("sonnet-5-5", "Claude Sonnet 5.5; disabled unless listed in LLM_ARMS"),
    ),
    "retriever": (
        Arm("sim_k4", "Similarity search, k = 4"),
        Arm("mmr_k4", "MMR, k = 4, fetch_k = 16, λ = 0.5"),
        Arm("mmr_k8", "MMR, k = 8, fetch_k = 24, λ = 0.7"),
    ),
    "memory": (
        Arm("buffer", "All messages, trimmed to the history token budget"),
        Arm("window_6", "Last 6 messages (3 turns)"),
        Arm("summary", "Rolling summary refreshed every 4 turns + last 2 messages"),
    ),
}


def arm_ids(axis: Axis) -> tuple[str, ...]:
    return tuple(arm.id for arm in CATALOG[axis])
