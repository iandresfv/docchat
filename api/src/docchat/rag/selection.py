"""The selection policy: which arms a new conversation gets. ε-greedy, per axis.

With probability ε an axis explores: a uniformly random enabled arm. Otherwise it exploits:
the enabled arm with the best mean score among those with at least `min_samples` scores; while
no arm has that many, it picks uniformly, since there is nothing to exploit yet. Each axis is
chosen on its own, so the marginal means drive each choice.
"""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from docchat.rag.components.catalog import AXES, Axis


@dataclass(frozen=True, slots=True)
class ArmStats:
    scores: int
    mean: float  # of thumbs in [-1, 1]


type AxisStats = Mapping[str, ArmStats]


def select_arm(
    enabled: Sequence[str],
    stats: AxisStats,
    *,
    epsilon: float,
    min_samples: int,
    rng: random.Random,
) -> str:
    if not enabled:
        raise ValueError("an axis needs at least one enabled arm")
    sampled = [arm for arm in enabled if arm in stats and stats[arm].scores >= min_samples]
    if rng.random() < epsilon or not sampled:
        return rng.choice(list(enabled))
    # Ties go to the arm listed first, so the order of *_ARMS breaks them deterministically.
    return max(sampled, key=lambda arm: (stats[arm].mean, -list(enabled).index(arm)))


def select_arms(
    enabled: Mapping[Axis, Sequence[str]],
    stats: Mapping[Axis, AxisStats],
    *,
    epsilon: float,
    min_samples: int,
    rng: random.Random,
) -> dict[Axis, str]:
    return {
        axis: select_arm(
            enabled[axis], stats.get(axis, {}), epsilon=epsilon, min_samples=min_samples, rng=rng
        )
        for axis in AXES
    }
