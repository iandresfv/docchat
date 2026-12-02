import operator
from dataclasses import dataclass
from typing import Annotated, Protocol, TypedDict
from uuid import UUID

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from docchat.ports.vector_index import ScoredChunk
from docchat.rag.usage import TokenUsage


class Retriever(Protocol):
    def retrieve(self, query: str, *, pdf_id: UUID) -> list[ScoredChunk]: ...


class ChatState(TypedDict, total=False):
    question: str  # as the user wrote it
    history: list[BaseMessage]  # earlier turns, already shaped by the memory strategy
    standalone_question: str  # the question rewritten to stand alone; == question on turn 1
    sources: list[ScoredChunk]
    answer: str
    finish_reason: str | None  # Anthropic's stop_reason: end_turn, max_tokens…
    # Each node adds its model call's usage; the reducer sums them.
    usage: Annotated[TokenUsage, operator.add]


@dataclass(frozen=True, slots=True)
class ChatContext:
    """Fixed for one run: which PDF, and the conversation's arms. Passed as LangGraph's run
    context, so one compiled graph serves every combination of arms."""

    pdf_id: UUID
    model: str  # the Anthropic model id, for pricing
    llm: BaseChatModel
    condenser: BaseChatModel
    retriever: Retriever
