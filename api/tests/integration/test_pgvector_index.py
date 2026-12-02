"""The pgvector adapter against the real extension, with the same expectations as the
in-memory index (tests/unit/test_memory_index.py) and Pinecone's live test."""

import math
import uuid
from collections.abc import Callable, Sequence

import pytest

from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.adapters.vector.pgvector_index import PgvectorIndex
from docchat.ports.vector_index import Chunk, VectorIndex

DIMENSIONS = 1024


def unit(angle: float) -> list[float]:
    """A 1024-d unit vector in the plane of the first two axes."""
    return [math.cos(angle), math.sin(angle), *([0.0] * (DIMENSIONS - 2))]


def chunk(pdf_id: uuid.UUID, ordinal: int, angle: float) -> Chunk:
    return Chunk(f"{pdf_id}:0001:{ordinal:04d}", pdf_id, 1, ordinal, f"text {ordinal}", unit(angle))


@pytest.fixture(params=["pgvector", "memory"])
def index(request: pytest.FixtureRequest, database_url: str) -> VectorIndex:
    return PgvectorIndex.connect(database_url) if request.param == "pgvector" else InMemoryIndex()


@pytest.fixture
def pdfs(
    uploaded_pdf: Callable[[bytes], uuid.UUID], make_pdf: Callable[[Sequence[str]], bytes]
) -> tuple[uuid.UUID, uuid.UUID]:
    return uploaded_pdf(make_pdf(["a"])), uploaded_pdf(make_pdf(["b"]))


def test_search_ranks_by_cosine_within_one_pdf(
    index: VectorIndex, pdfs: tuple[uuid.UUID, uuid.UUID]
) -> None:
    a, b = pdfs
    index.upsert([chunk(a, 0, 0.0), chunk(a, 1, 0.9), chunk(a, 2, math.pi / 2), chunk(b, 0, 0.0)])

    found = index.search(unit(0.0), pdf_id=a, k=2)

    assert [s.chunk.ordinal for s in found] == [0, 1]
    assert found[0].score == pytest.approx(1.0, abs=1e-5)
    assert found[1].score == pytest.approx(math.cos(0.9), abs=1e-5)
    assert all(s.chunk.pdf_id == a and s.chunk.embedding is None for s in found)
    assert index.search(unit(0.0), pdf_id=a, k=1, include_embeddings=True)[0].chunk.embedding


def test_upsert_replaces_and_delete_is_per_pdf(
    index: VectorIndex, pdfs: tuple[uuid.UUID, uuid.UUID]
) -> None:
    a, b = pdfs
    index.upsert([chunk(a, 0, 0.0), chunk(b, 0, 0.0)])
    index.upsert([chunk(a, 0, math.pi / 2)])

    assert index.count(a) == 1
    assert index.search(unit(math.pi / 2), pdf_id=a, k=1)[0].score == pytest.approx(1, abs=1e-5)
    index.delete_pdf(a)
    assert (index.count(a), index.count(b)) == (0, 1)
    assert index.healthcheck()
