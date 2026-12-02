"""Retrieval metrics per retriever arm: does the right page come back, and how high?

Relevance is binary and by page: a chunk is relevant when its page holds the answer.

- hit@k: the share of questions with at least one relevant chunk among the k returned.
- MRR: the mean of 1 / rank of the first relevant chunk (0 when none is returned).
- nDCG@k: the ranking against the ideal one (every relevant chunk first), with the gain of
  each position discounted by log2(rank + 1).
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from docchat.evals.corpus import EVAL_PDF_ID, Corpus, GoldenItem, mean
from docchat.rag.components.retrievers import VectorIndexRetriever


@dataclass(frozen=True, slots=True)
class RankScores:
    hit: float
    reciprocal_rank: float
    ndcg: float


@dataclass(frozen=True, slots=True)
class ArmScores:
    arm: str
    k: int
    hit_rate: float
    mrr: float
    ndcg: float
    misses: list[str]  # ids of the questions with no relevant chunk


def rank_scores(
    returned_pages: Sequence[int], relevant: frozenset[int], relevant_count: int
) -> RankScores:
    gains = [1.0 if page in relevant else 0.0 for page in returned_pages]
    first = next((rank for rank, gain in enumerate(gains, 1) if gain), None)
    dcg = sum(gain / math.log2(rank + 1) for rank, gain in enumerate(gains, 1))
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(relevant_count, len(gains)) + 1))
    return RankScores(
        hit=1.0 if first else 0.0,
        reciprocal_rank=1 / first if first else 0.0,
        ndcg=dcg / ideal if ideal else 0.0,
    )


def evaluate_arm(
    arm: str,
    retriever: VectorIndexRetriever,
    corpus: Corpus,
    golden: Sequence[GoldenItem],
) -> ArmScores:
    scores: list[RankScores] = []
    misses = []
    for item in golden:
        found = retriever.retrieve(item.question, pdf_id=EVAL_PDF_ID)
        score = rank_scores(
            [s.chunk.page for s in found], item.pages, corpus.relevant_chunks(item.pages)
        )
        scores.append(score)
        if not score.hit:
            misses.append(item.id)
    return ArmScores(
        arm=arm,
        k=retriever.k,
        hit_rate=mean([s.hit for s in scores]),
        mrr=mean([s.reciprocal_rank for s in scores]),
        ndcg=mean([s.ndcg for s in scores]),
        misses=misses,
    )


def evaluate(
    arms: Sequence[str],
    retriever_for: Callable[[str], VectorIndexRetriever],
    corpus: Corpus,
    golden: Sequence[GoldenItem],
) -> list[ArmScores]:
    return [evaluate_arm(arm, retriever_for(arm), corpus, golden) for arm in arms]
