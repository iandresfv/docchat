import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from langchain_core.embeddings import Embeddings

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.settings import Settings
from docchat.ports.vector_index import Chunk
from docchat.rag.chunking import chunk_pages

EVAL_PDF_ID = UUID("00000000-0000-4000-8000-00000000e7a1")


@dataclass(frozen=True, slots=True)
class GoldenItem:
    id: str
    question: str
    pages: frozenset[int]  # where the answer is
    reference: str  # what a good answer says


def load_golden(path: Path) -> list[GoldenItem]:
    items = []
    for line in path.read_text().splitlines():
        if line.strip():
            raw = json.loads(line)
            items.append(
                GoldenItem(raw["id"], raw["question"], frozenset(raw["pages"]), raw["reference"])
            )
    return items


@dataclass(frozen=True, slots=True)
class Corpus:
    index: InMemoryIndex
    chunk_pages: list[int]  # the page of every chunk, to count the relevant ones

    def relevant_chunks(self, pages: frozenset[int]) -> int:
        return sum(page in pages for page in self.chunk_pages)


def build_corpus(pdf: Path, settings: Settings, embeddings: Embeddings) -> Corpus:
    """Chunked and embedded exactly as ingestion does, in an in-memory index: the scores
    measure the retriever arms, not the vector store's approximation."""
    with pdf.open("rb") as file:
        pages = PypdfExtractor().extract(file, max_pages=settings.max_pdf_pages)
    chunks = chunk_pages(
        EVAL_PDF_ID, pages, size=settings.chunk_size, overlap=settings.chunk_overlap
    )
    vectors = embeddings.embed_documents([chunk.text for chunk in chunks])
    index = InMemoryIndex()
    index.upsert(
        [
            Chunk(c.id, EVAL_PDF_ID, c.page, c.ordinal, c.text, vector)
            for c, vector in zip(chunks, vectors, strict=True)
        ]
    )
    return Corpus(index, [chunk.page for chunk in chunks])


class CachedEmbeddings(Embeddings):
    """Embeds each query once, however many arms ask: the arms share their questions."""

    def __init__(self, inner: Embeddings) -> None:
        self._inner = inner
        self._queries: dict[str, list[float]] = {}

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._inner.embed_documents(texts)

    def warm(self, queries: Sequence[str]) -> None:
        """Embed every query in one request (as queries, not documents) instead of one request
        each: Voyage's free tier allows three requests a minute."""
        batch = getattr(self._inner, "_embed_regular", None)  # VoyageAIEmbeddings' batch call
        if batch is None:
            return
        missing = [q for q in dict.fromkeys(queries) if q not in self._queries]
        if missing:
            self._queries.update(zip(missing, batch(missing, "query"), strict=True))

    def embed_query(self, text: str) -> list[float]:
        if text not in self._queries:
            self._queries[text] = self._inner.embed_query(text)
        return self._queries[text]


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0
