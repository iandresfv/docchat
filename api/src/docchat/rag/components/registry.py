"""Builds the LangChain components from settings, and keeps one per experiment arm.

Nothing else names an embeddings vendor; the arms' definitions live in `catalog.py`.
"""

from collections.abc import Callable

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_voyageai import VoyageAIEmbeddings
from pydantic import SecretStr

from docchat.core.settings import Settings, require_secret
from docchat.ports.vector_index import VectorIndex
from docchat.rag.components.llms import MODELS, build_chat_model
from docchat.rag.components.memories import (
    BufferMemory,
    MemoryStrategy,
    SummaryMemory,
    WindowMemory,
)
from docchat.rag.components.retrievers import VectorIndexRetriever

# Condensing writes one question: a short ceiling is enough.
CONDENSE_MAX_TOKENS = 200

RETRIEVERS: dict[str, dict[str, float | int]] = {
    "sim_k4": {"k": 4},
    "mmr_k4": {"k": 4, "fetch_k": 16, "lambda_mult": 0.5},
    "mmr_k8": {"k": 8, "fetch_k": 24, "lambda_mult": 0.7},
}

type ChatModelFactory = Callable[[str, int], BaseChatModel]


def build_embeddings(settings: Settings) -> Embeddings:
    # Voyage embeds a query and a document differently (input_type); LangChain's
    # embed_query and embed_documents pick the right one.
    return VoyageAIEmbeddings(
        model=settings.embedding_model,
        output_dimension=settings.embedding_dimensions,
        voyage_api_key=SecretStr(require_secret(settings.voyage_api_key, "VOYAGE_API_KEY")),
    )


class ComponentRegistry:
    """One chat model and one retriever per arm, built on first use and reused: they hold
    HTTP clients and connection pools, not per-request state."""

    def __init__(
        self,
        settings: Settings,
        *,
        index: VectorIndex,
        embeddings: Callable[[], Embeddings],
        chat_models: ChatModelFactory | None = None,
    ) -> None:
        self._settings = settings
        self._index = index
        # A factory: building Voyage's client needs its key, which only answering does.
        self._embeddings_factory = embeddings
        self._embeddings: Embeddings | None = None
        self._chat_models = chat_models or (
            lambda arm, max_tokens: build_chat_model(settings, arm, max_tokens=max_tokens)
        )
        self._llms: dict[tuple[str, int], BaseChatModel] = {}
        self._retrievers: dict[str, VectorIndexRetriever] = {}

    def model_name(self, llm_arm: str) -> str:
        return MODELS[llm_arm]

    def llm(self, llm_arm: str) -> BaseChatModel:
        return self._llm(llm_arm, self._settings.llm_max_output_tokens)

    def condenser(self, llm_arm: str) -> BaseChatModel:
        return self._llm(llm_arm, CONDENSE_MAX_TOKENS)

    def retriever(self, retriever_arm: str) -> VectorIndexRetriever:
        if retriever_arm not in self._retrievers:
            spec = RETRIEVERS[retriever_arm]
            fetch_k = spec.get("fetch_k")
            self._retrievers[retriever_arm] = VectorIndexRetriever(
                index=self._index,
                embeddings=self.embeddings(),
                k=int(spec["k"]),
                fetch_k=int(fetch_k) if fetch_k is not None else None,
                lambda_mult=float(spec.get("lambda_mult", 0.5)),
            )
        return self._retrievers[retriever_arm]

    def memory(self, memory_arm: str) -> MemoryStrategy:
        match memory_arm:
            case "buffer":
                return BufferMemory(token_budget=self._settings.history_token_budget)
            case "window_6":
                return WindowMemory(size=6)
            case "summary":
                return SummaryMemory(refresh_every=4, keep_last=2)
        raise KeyError(memory_arm)

    def embeddings(self) -> Embeddings:
        if self._embeddings is None:
            self._embeddings = self._embeddings_factory()
        return self._embeddings

    def _llm(self, arm: str, max_tokens: int) -> BaseChatModel:
        if (arm, max_tokens) not in self._llms:
            self._llms[arm, max_tokens] = self._chat_models(arm, max_tokens)
        return self._llms[arm, max_tokens]
