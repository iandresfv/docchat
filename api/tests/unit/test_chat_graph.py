"""The chat graph with a scripted chat model and an in-memory index: no network."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatResult

from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.ports.vector_index import Chunk, ScoredChunk
from docchat.rag.components.retrievers import VectorIndexRetriever
from docchat.rag.graph import build_chat_graph, with_cache_breakpoint
from docchat.rag.state import ChatContext

PDF_ID = UUID("00000000-0000-4000-8000-000000000001")
MODEL = "claude-haiku-5-5"
TEXTS = {
    3: "The worker retries a failed ingestion three times with backoff.",
    7: "Chat answers are generated in the API process, never queued.",
}


class ScriptedModel(GenericFakeChatModel):
    """Answers with the given messages in order, and keeps every prompt it received."""

    prompts: list[list[BaseMessage]] = []  # noqa: RUF012  (pydantic field)

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.prompts.append(messages)
        return super()._generate(messages, *args, **kwargs)


def reply(text: str, *, tokens_in: int = 100, tokens_out: int = 20) -> AIMessage:
    return AIMessage(
        text,
        usage_metadata={
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
        },
        response_metadata={"stop_reason": "end_turn"},
    )


class SpyRetriever:
    def __init__(self, inner: VectorIndexRetriever) -> None:
        self.inner = inner
        self.queries: list[str] = []

    def retrieve(self, query: str, *, pdf_id: UUID) -> list[ScoredChunk]:
        self.queries.append(query)
        return self.inner.retrieve(query, pdf_id=pdf_id)


@pytest.fixture
def retriever() -> SpyRetriever:
    embeddings = DeterministicFakeEmbedding(size=16)
    index = InMemoryIndex()
    index.upsert(
        [
            Chunk(f"{PDF_ID}:{page:04d}:0000", PDF_ID, page, 0, text, embeddings.embed_query(text))
            for page, text in TEXTS.items()
        ]
    )
    return SpyRetriever(VectorIndexRetriever(index=index, embeddings=embeddings, k=2))


def context(model: ScriptedModel, retriever: SpyRetriever) -> ChatContext:
    return ChatContext(pdf_id=PDF_ID, model=MODEL, llm=model, condenser=model, retriever=retriever)


async def test_a_first_question_skips_condensing(retriever: SpyRetriever) -> None:
    model = ScriptedModel(messages=iter([reply("It retries three times [p.3].")]), prompts=[])

    state = await build_chat_graph().ainvoke(
        {"question": "How many retries?", "history": []}, context=context(model, retriever)
    )

    assert len(model.prompts) == 1
    assert retriever.queries == ["How many retries?"]
    assert state["standalone_question"] == "How many retries?"
    assert state["answer"] == "It retries three times [p.3]."
    assert {source.chunk.page for source in state["sources"]} == {3, 7}
    assert state["finish_reason"] == "end_turn"


async def test_a_follow_up_is_condensed_and_retrieval_uses_the_rewrite(
    retriever: SpyRetriever,
) -> None:
    model = ScriptedModel(
        messages=iter(
            [
                reply("Where are chat answers generated?", tokens_in=50, tokens_out=8),
                reply("In the API [p.7]."),
            ]
        ),
        prompts=[],
    )
    history: Sequence[BaseMessage] = [
        HumanMessage("Are chat answers queued like ingestion?"),
        AIMessage("No: only ingestion is queued [p.7]."),
    ]

    state = await build_chat_graph().ainvoke(
        {"question": "Then where are they generated?", "history": list(history)},
        context=context(model, retriever),
    )

    assert retriever.queries == ["Where are chat answers generated?"]
    condense_prompt = model.prompts[0][-1].text
    assert "User: Are chat answers queued like ingestion?" in condense_prompt
    assert "Follow-up question: Then where are they generated?" in condense_prompt
    # The answer is asked with the user's own words, after the history.
    assert model.prompts[1][-1].text.endswith("Question: Then where are they generated?")
    usage = state["usage"]
    assert (usage.model, usage.input_tokens, usage.output_tokens) == (MODEL, 150, 28)
    assert usage.cost_usd > 0


async def test_the_prompt_carries_page_tagged_excerpts_and_a_cache_breakpoint(
    retriever: SpyRetriever,
) -> None:
    model = ScriptedModel(messages=iter([reply("rewritten"), reply("answer")]), prompts=[])
    history = [HumanMessage("first question"), AIMessage("first answer [p.3]")]

    await build_chat_graph().ainvoke(
        {"question": "next?", "history": history}, context=context(model, retriever)
    )

    system, *earlier, last = model.prompts[1]
    assert "[p.N]" in system.text
    assert "<excerpts>\n[p." in last.text
    assert earlier[0].content == "first question"
    assert earlier[-1].content == [
        {"type": "text", "text": "first answer [p.3]", "cache_control": {"type": "ephemeral"}}
    ]


def test_the_breakpoint_marks_only_the_last_message_and_copies_it() -> None:
    history: list[BaseMessage] = [HumanMessage("a"), AIMessage("b")]

    marked = with_cache_breakpoint(history)

    assert marked[0] is history[0]
    assert history[-1].content == "b"
    assert with_cache_breakpoint([]) == []


def test_mmr_retrieval_picks_k_of_the_fetched_candidates(retriever: SpyRetriever) -> None:
    mmr = VectorIndexRetriever(
        index=retriever.inner.index, embeddings=retriever.inner.embeddings, k=1, fetch_k=2
    )

    assert len(mmr.retrieve("retries", pdf_id=PDF_ID)) == 1
