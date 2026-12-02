"""The memory arms: how much of the conversation the model sees on each turn.

Every message is stored in Postgres; a strategy only decides what part of that history goes
into the prompt. Strategies are pure apart from the summary arm's model call, and return any
new summary for the caller to store: `rag/` writes no SQL.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    trim_messages,
)

from docchat.observability.metrics import LLM_LATENCY_SECONDS
from docchat.rag.prompts import SUMMARY_SYSTEM_PROMPT, summary_prompt
from docchat.rag.usage import TokenUsage


@dataclass(frozen=True, slots=True)
class HistoryMessage:
    seq: int
    message: BaseMessage


@dataclass(frozen=True, slots=True)
class Summary:
    """The `summary` arm's rolling summary: the conversation up to message `upto_seq`."""

    text: str | None = None
    upto_seq: int | None = None


@dataclass(frozen=True, slots=True)
class ShapedHistory:
    messages: list[BaseMessage]
    # A summary to store when this turn refreshed it; None when unchanged.
    new_summary: Summary | None = None
    # What refreshing the summary cost; counted in the answer's usage.
    usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass(frozen=True, slots=True)
class MemoryInputs:
    history: Sequence[HistoryMessage]
    summary: Summary
    summarizer: BaseChatModel  # the conversation's LLM, used by the summary arm only
    model: str


class MemoryStrategy(Protocol):
    async def shape(self, inputs: MemoryInputs) -> ShapedHistory: ...


@dataclass(frozen=True, slots=True)
class BufferMemory:
    """Everything, cut from the oldest end to fit `token_budget` (approximate tokens)."""

    token_budget: int

    async def shape(self, inputs: MemoryInputs) -> ShapedHistory:
        messages = [item.message for item in inputs.history]
        kept = trim_messages(
            messages,
            max_tokens=self.token_budget,
            token_counter="approximate",  # ~4 characters a token; no API call
            strategy="last",
            start_on="human",  # never open the history with half a turn
        )
        return ShapedHistory(list(kept))


@dataclass(frozen=True, slots=True)
class WindowMemory:
    """The last `size` messages: `size // 2` turns."""

    size: int

    async def shape(self, inputs: MemoryInputs) -> ShapedHistory:
        window = [item.message for item in inputs.history[-self.size :]]
        while window and not isinstance(window[0], HumanMessage):
            window = window[1:]
        return ShapedHistory(window)


@dataclass(frozen=True, slots=True)
class SummaryMemory:
    """A rolling summary plus the messages after it.

    Every `refresh_every` completed turns, the summary is rewritten to cover everything but the
    last `keep_last` messages (one model call); between refreshes, the turns after the summary
    are passed as they are, so nothing falls through.
    """

    refresh_every: int = 4
    keep_last: int = 2

    async def shape(self, inputs: MemoryInputs) -> ShapedHistory:
        summary = inputs.summary
        usage = TokenUsage()
        new_summary: Summary | None = None
        if self.due(inputs.history):
            folded = inputs.history[: -self.keep_last]
            summary, usage = await self._summarize(inputs, folded)
            new_summary = summary
        after = [
            item.message
            for item in inputs.history
            if summary.upto_seq is None or item.seq > summary.upto_seq
        ]
        return ShapedHistory(with_summary(after, summary.text), new_summary, usage)

    def due(self, history: Sequence[HistoryMessage]) -> bool:
        turns = sum(isinstance(item.message, HumanMessage) for item in history)
        return turns > 0 and turns % self.refresh_every == 0 and len(history) > self.keep_last

    async def _summarize(
        self, inputs: MemoryInputs, folded: Sequence[HistoryMessage]
    ) -> tuple[Summary, TokenUsage]:
        new = [
            item.message
            for item in folded
            if inputs.summary.upto_seq is None or item.seq > inputs.summary.upto_seq
        ]
        prompt = summary_prompt(inputs.summary.text, new)
        with LLM_LATENCY_SECONDS.labels(inputs.model, "summarize").time():
            reply = await inputs.summarizer.ainvoke(
                [SystemMessage(SUMMARY_SYSTEM_PROMPT), HumanMessage(prompt)]
            )
        return Summary(reply.text.strip(), folded[-1].seq), TokenUsage.of(inputs.model, reply)


def with_summary(messages: list[BaseMessage], summary: str | None) -> list[BaseMessage]:
    """Fold the summary into the first remaining question, which keeps the history a strict
    alternation of turns without inventing one."""
    if not summary:
        return messages
    note = f"<conversation_summary>\n{summary}\n</conversation_summary>"
    if messages and isinstance(messages[0], HumanMessage):
        return [HumanMessage(f"{note}\n\n{messages[0].text}"), *messages[1:]]
    return [HumanMessage(note), AIMessage("Understood."), *messages]
