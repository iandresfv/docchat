from dataclasses import dataclass
from uuid import UUID

from langchain_core.embeddings import Embeddings

from docchat.observability.metrics import RETRIEVAL_SECONDS
from docchat.ports.vector_index import ScoredChunk, VectorIndex
from docchat.rag.mmr import mmr


@dataclass(frozen=True, slots=True)
class VectorIndexRetriever:
    """Similarity search over one PDF's chunks, re-ranked with MMR when `fetch_k` is set.

    Not a LangChain `BaseRetriever`: that returns `Document`s and drops the similarity scores
    the sources carry to the client.
    """

    index: VectorIndex
    embeddings: Embeddings
    k: int
    fetch_k: int | None = None  # MMR: pick k out of the fetch_k closest
    lambda_mult: float = 0.5

    def retrieve(self, query: str, *, pdf_id: UUID) -> list[ScoredChunk]:
        backend = type(self.index).__name__.removesuffix("Index").lower()
        with RETRIEVAL_SECONDS.labels(backend).time():
            return self._retrieve(query, pdf_id=pdf_id)

    def _retrieve(self, query: str, *, pdf_id: UUID) -> list[ScoredChunk]:
        # Voyage embeds a query differently from a document (input_type="query").
        vector = self.embeddings.embed_query(query)
        if self.fetch_k is None:
            return self.index.search(vector, pdf_id=pdf_id, k=self.k)
        candidates = self.index.search(
            vector, pdf_id=pdf_id, k=self.fetch_k, include_embeddings=True
        )
        return mmr(candidates, k=self.k, lambda_mult=self.lambda_mult)
