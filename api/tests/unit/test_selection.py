import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from docchat.rag.components.catalog import Axis
from docchat.rag.selection import ArmStats, select_arm, select_arms

ARMS = ["sim_k4", "mmr_k4", "mmr_k8"]


def test_a_seeded_policy_is_repeatable() -> None:
    picks = [
        select_arm(ARMS, {}, epsilon=0.2, min_samples=5, rng=random.Random(42)) for _ in range(5)
    ]

    assert len(set(picks)) == 1


def test_without_enough_samples_every_arm_gets_explored() -> None:
    rng = random.Random(1)
    stats = {"mmr_k8": ArmStats(scores=3, mean=1.0)}  # ahead, but under min_samples

    picks = {select_arm(ARMS, stats, epsilon=0.0, min_samples=5, rng=rng) for _ in range(200)}

    assert picks == set(ARMS)


def test_epsilon_one_ignores_the_scores() -> None:
    rng = random.Random(2)
    stats = {arm: ArmStats(50, 0.9 if arm == "mmr_k8" else -0.9) for arm in ARMS}

    picks = [select_arm(ARMS, stats, epsilon=1.0, min_samples=5, rng=rng) for _ in range(300)]

    assert all(80 < picks.count(arm) < 120 for arm in ARMS)


@given(
    best=st.sampled_from(ARMS),
    lead=st.floats(min_value=0.05, max_value=1.0),
    others=st.lists(st.floats(min_value=-1.0, max_value=0.9), min_size=3, max_size=3),
    samples=st.integers(min_value=5, max_value=500),
    seed=st.integers(),
)
def test_with_epsilon_zero_the_policy_converges_on_the_arm_ahead(
    best: str, lead: float, others: list[float], samples: int, seed: int
) -> None:
    top = max(others) + lead
    stats = {
        arm: ArmStats(samples, min(top, 1.0) if arm == best else min(mean, top - lead))
        for arm, mean in zip(ARMS, others, strict=True)
    }

    pick = select_arm(ARMS, stats, epsilon=0.0, min_samples=5, rng=random.Random(seed))

    assert pick == best


def test_each_axis_is_chosen_from_its_own_arms() -> None:
    enabled: dict[Axis, list[str]] = {
        "llm": ["haiku-5-5"],
        "retriever": ARMS,
        "memory": ["buffer", "summary"],
    }

    arms = select_arms(enabled, {}, epsilon=0.2, min_samples=5, rng=random.Random(3))

    assert arms["llm"] == "haiku-5-5"
    assert arms["retriever"] in ARMS and arms["memory"] in {"buffer", "summary"}


def test_an_axis_without_arms_is_an_error() -> None:
    with pytest.raises(ValueError, match="at least one"):
        select_arm([], {}, epsilon=0.0, min_samples=1, rng=random.Random())
