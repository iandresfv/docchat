import math
from pathlib import Path

import pytest

from docchat.evals.corpus import load_golden
from docchat.evals.retrieval import rank_scores

GOLDEN = Path(__file__).parents[2] / "evals" / "golden" / "sample.jsonl"


def test_a_relevant_chunk_first_scores_one_everywhere() -> None:
    assert rank_scores([3, 1, 2], frozenset({3}), relevant_count=1) == pytest.approx(
        rank_scores([3], frozenset({3}), 1)
    )
    scores = rank_scores([3, 1, 2], frozenset({3}), relevant_count=1)
    assert (scores.hit, scores.reciprocal_rank, scores.ndcg) == (1, 1, 1)


def test_a_relevant_chunk_second_halves_the_reciprocal_rank() -> None:
    scores = rank_scores([1, 3, 2], frozenset({3}), relevant_count=1)

    assert scores.reciprocal_rank == 0.5
    assert scores.ndcg == pytest.approx(1 / math.log2(3))


def test_ndcg_compares_with_every_relevant_chunk_ranked_first() -> None:
    # Two relevant chunks exist; one came back, first.
    scores = rank_scores([3, 1], frozenset({3}), relevant_count=2)

    assert scores.ndcg == pytest.approx(1 / (1 + 1 / math.log2(3)))


def test_nothing_relevant_scores_zero() -> None:
    scores = rank_scores([1, 2], frozenset({3}), relevant_count=1)

    assert (scores.hit, scores.reciprocal_rank, scores.ndcg) == (0, 0, 0)


def test_the_golden_set_is_well_formed() -> None:
    items = load_golden(GOLDEN)

    assert len(items) >= 30
    assert len({item.id for item in items}) == len(items)
    assert all(item.pages and item.pages <= set(range(1, 6)) and item.reference for item in items)
