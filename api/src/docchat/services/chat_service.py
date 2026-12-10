"""A conversation turn: one question, one answer.

`prepare` runs the checks and records the question; then `ask` answers in one response, or
`stream` publishes the answer as events while it is generated.

The turn is short transactions around the model call, not one long one: a transaction held
open for the seconds an answer takes would keep a pooled connection busy the whole time, and a
burst of questions would exhaust the pool. Writes after the model call open their own session:
a stream outlives the request that started it.
"""

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, cast

import anyio
import structlog
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.core.errors import (
    Conflict,
    ErrorCode,
    NotFound,
    PdfNotReady,
    UpstreamUnavailable,
    problem_body,
)
from docchat.db.models import Message, MessageRole, PdfStatus
from docchat.db.repositories.conversations import ConversationRepository
from docchat.db.repositories.messages import MessageRepository
from docchat.db.repositories.pdfs import PdfRepository
from docchat.db.repositories.usage import UsageRepository
from docchat.db.session import Database
from docchat.observability.langfuse import Tracer, TurnTrace
from docchat.observability.metrics import TTFT_SECONDS, record_usage
from docchat.ports.vector_index import ScoredChunk
from docchat.rag.components.errors import UPSTREAM_ERRORS
from docchat.rag.components.memories import (
    HistoryMessage,
    MemoryInputs,
    MemoryStrategy,
    ShapedHistory,
    Summary,
)
from docchat.rag.components.registry import ComponentRegistry
from docchat.rag.graph import ChatGraph
from docchat.rag.state import ChatContext, ChatState
from docchat.rag.usage import TokenUsage
from docchat.services.budget_service import BudgetService

logger = structlog.get_logger("docchat.chat")

SNIPPET_LENGTH = 240
UPSTREAM_DETAIL = "The model or the search is not available right now: try again shortly."

type Emit = Callable[[str, Any], Awaitable[None]]
# custom: the sources retrieve writes; messages: model tokens, tagged with their node;
# updates: what each node returns (usage, stop reason). A list, not a tuple: only a list makes
# LangGraph yield (mode, chunk) pairs.
STREAM_MODES: list[Literal["custom", "messages", "updates"]] = ["custom", "messages", "updates"]


@dataclass(frozen=True, slots=True)
class PreparedTurn:
    user_id: uuid.UUID
    question: Message
    history: list[Message]
    context: ChatContext
    memory: MemoryStrategy
    summary: Summary
    # Known before the answer exists, so the stream can name it in its first event.
    answer_id: uuid.UUID = field(default_factory=uuid.uuid4)
    # The answer's Langfuse trace; None with tracing off.
    trace: TurnTrace | None = None


@dataclass(frozen=True, slots=True)
class Turn:
    question: Message
    answer: Message


@dataclass(slots=True)
class _Draft:
    parts: list[str] = field(default_factory=list)
    sources: list[ScoredChunk] = field(default_factory=list)
    usage: TokenUsage = field(default_factory=TokenUsage)
    finish_reason: str | None = None

    @property
    def text(self) -> str:
        return "".join(self.parts)


class ChatService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        database: Database,
        conversations: ConversationRepository,
        messages: MessageRepository,
        pdfs: PdfRepository,
        budget: BudgetService,
        registry: ComponentRegistry,
        graph: ChatGraph,
        tracer: Tracer | None = None,
    ) -> None:
        self._session = session
        self._database = database
        self._conversations = conversations
        self._messages = messages
        self._pdfs = pdfs
        self._budget = budget
        self._registry = registry
        self._graph = graph
        self._tracer = tracer or Tracer()

    async def prepare(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, content: str
    ) -> PreparedTurn:
        """Everything that can fail before an answer starts: ownership (404), the PDF (409),
        the limits (409/429). The question is committed at the end."""
        stats = await self._conversations.get_owned(user_id, conversation_id)
        if stats is None:
            raise NotFound(f"Conversation {conversation_id} does not exist.")
        conversation = stats.conversation
        pdf = await self._pdfs.get_owned(user_id, conversation.pdf_id)
        if pdf is None or pdf.status != PdfStatus.READY:
            status = pdf.status if pdf else "gone"
            raise PdfNotReady(
                f"PDF {conversation.pdf_id} is {status}: wait until it is ready.",
                code=ErrorCode.PDF_NOT_READY,
                params={"status": status},
            )
        await self._budget.admit_question(user_id, messages_so_far=stats.message_count)

        seq = await self._messages.next_seq(conversation_id)
        history = await self._messages.history(conversation_id, before_seq=seq)
        question = await self._record_question(conversation_id, seq, content)
        context = ChatContext(
            pdf_id=conversation.pdf_id,
            model=self._registry.model_name(conversation.llm),
            llm=self._registry.llm(conversation.llm),
            condenser=self._registry.condenser(conversation.llm),
            retriever=self._registry.retriever(conversation.retriever),
        )
        summary = Summary(conversation.summary, conversation.summary_upto_seq)
        answer_id = uuid.uuid4()
        trace_id = self._tracer.trace_id(answer_id)
        trace = None
        if trace_id is not None:
            arms = {
                "llm": conversation.llm,
                "retriever": conversation.retriever,
                "memory": conversation.memory,
            }
            trace = TurnTrace(
                trace_id, user_id, conversation_id, arms, {"pdf_id": str(conversation.pdf_id)}
            )
        return PreparedTurn(
            user_id,
            question,
            history,
            context,
            self._registry.memory(conversation.memory),
            summary,
            answer_id=answer_id,
            trace=trace,
        )

    async def ask(self, user_id: uuid.UUID, conversation_id: uuid.UUID, content: str) -> Turn:
        turn = await self.prepare(user_id, conversation_id, content)
        started = time.perf_counter()
        try:
            with self._tracer.turn(turn.trace) as callbacks:
                shaped = await self._shape(turn)
                state = await self._graph.ainvoke(
                    _graph_input(turn, shaped),
                    context=turn.context,
                    config={"callbacks": callbacks},
                )
        except UPSTREAM_ERRORS as exc:
            await self._forget(turn.question)
            logger.warning("chat.upstream_failed", error=f"{type(exc).__name__}: {exc}")
            raise UpstreamUnavailable(UPSTREAM_DETAIL, code=ErrorCode.MODEL_UNAVAILABLE) from exc
        except Exception:
            await self._forget(turn.question)
            raise
        draft = _Draft(
            parts=[state["answer"]],
            sources=state["sources"],
            usage=shaped.usage + state["usage"],
            finish_reason=state.get("finish_reason"),
        )
        answer = await self._save_answer(turn, draft, started, history_size=len(shaped.messages))
        return Turn(turn.question, answer)

    async def stream(self, turn: PreparedTurn, emit: Emit) -> None:
        """Answer `turn`, publishing `message_start`, `sources`, `delta`…, `usage` and
        `message_end` through `emit`, or `error` once the stream has started.

        Runs in a task of its own. Cancelling it (the client went away) stops the model call
        and keeps what was generated, with `finish_reason="client_disconnect"`.
        """
        question = turn.question
        await emit(
            "message_start",
            {
                "user_message_id": str(question.id),
                "assistant_message_id": str(turn.answer_id),
                "seq": question.seq,
            },
        )
        draft = _Draft()
        started = time.perf_counter()
        history_size = 0
        try:
            with self._tracer.turn(turn.trace) as callbacks:
                shaped = await self._shape(turn)
                draft.usage, history_size = shaped.usage, len(shaped.messages)
                async for part in self._graph.astream(
                    _graph_input(turn, shaped),
                    context=turn.context,
                    config={"callbacks": callbacks},
                    stream_mode=STREAM_MODES,
                ):
                    await self._take(cast(tuple[str, Any], part), draft, started, emit)
        except asyncio.CancelledError:
            # Shielded: inside a cancelled task, every await would be cancelled again.
            with anyio.CancelScope(shield=True):
                await self._keep_partial(turn, draft, started, "client_disconnect")
            raise
        except Exception as exc:
            upstream = isinstance(exc, UPSTREAM_ERRORS)
            if upstream:
                logger.warning("chat.upstream_failed", error=f"{type(exc).__name__}: {exc}")
            else:
                logger.exception("chat.stream_failed")
            await self._keep_partial(turn, draft, started, "error")
            if upstream:
                error = problem_body(
                    503,
                    "upstream-unavailable",
                    UPSTREAM_DETAIL,
                    code=ErrorCode.MODEL_UNAVAILABLE,
                )
            else:
                error = problem_body(500, "internal")
            await emit("error", error)
            return
        answer = await self._save_answer(turn, draft, started, history_size=history_size)
        await emit("usage", draft.usage.as_dict())
        await emit("message_end", answer)

    async def _take(self, part: tuple[str, Any], draft: _Draft, started: float, emit: Emit) -> None:
        mode, chunk = part
        if mode == "custom" and "sources" in chunk:
            draft.sources = chunk["sources"]
            await emit("sources", [as_source(s) for s in draft.sources])
        elif mode == "messages":
            piece, metadata = chunk
            # Tokens of the answer only, not of the condensed question.
            if metadata.get("langgraph_node") == "generate" and (text := piece.text):
                if not draft.parts:
                    TTFT_SECONDS.observe(time.perf_counter() - started)
                draft.parts.append(text)
                await emit("delta", {"text": text})
        elif mode == "updates":
            for update in chunk.values():
                if update and "usage" in update:
                    draft.usage = draft.usage + update["usage"]
                if update and update.get("finish_reason"):
                    draft.finish_reason = update["finish_reason"]

    async def _record_question(self, conversation_id: uuid.UUID, seq: int, content: str) -> Message:
        """Committed before the model is called: the question is part of the conversation even
        if answering takes long. The unique (conversation, seq) pair refuses a second question
        sent while the first is still being answered."""
        try:
            question = await self._messages.add(
                Message(
                    conversation_id=conversation_id,
                    seq=seq,
                    role=MessageRole.HUMAN,
                    content=content,
                )
            )
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise Conflict(
                "Another question in this conversation is being answered: wait for it.",
                code=ErrorCode.ANSWER_IN_PROGRESS,
            ) from exc
        return question

    async def _shape(self, turn: PreparedTurn) -> ShapedHistory:
        """The history the memory arm lets the model see; stores a refreshed summary."""
        shaped = await turn.memory.shape(
            MemoryInputs(
                history=[HistoryMessage(m.seq, as_chat_message(m)) for m in turn.history],
                summary=turn.summary,
                summarizer=turn.context.llm,
                model=turn.context.model,
            )
        )
        if shaped.new_summary is not None and shaped.new_summary.text:
            async with self._database.session() as session:
                await ConversationRepository(session).save_summary(
                    turn.question.conversation_id,
                    shaped.new_summary.text,
                    shaped.new_summary.upto_seq or 0,
                )
                await session.commit()
            logger.info("chat.summary_refreshed", upto_seq=shaped.new_summary.upto_seq)
        return shaped

    async def _save_answer(
        self, turn: PreparedTurn, draft: _Draft, started: float, *, history_size: int = 0
    ) -> Message:
        latency_ms = round((time.perf_counter() - started) * 1000)
        answer = Message(
            id=turn.answer_id,
            conversation_id=turn.question.conversation_id,
            seq=turn.question.seq + 1,
            role=MessageRole.ASSISTANT,
            content=draft.text,
            sources=[as_source(source) for source in draft.sources],
            usage=draft.usage.as_dict() if draft.usage.model else None,
            latency_ms=latency_ms,
            trace_id=turn.trace.trace_id if turn.trace else None,
            finish_reason=draft.finish_reason,
        )
        async with self._database.session() as session:
            await MessageRepository(session).add(answer)
            if draft.usage.model:
                # With the answer, in one transaction. The ledger row outlives the conversation.
                UsageRepository(session).add_answer(
                    turn.user_id,
                    tokens=draft.usage.input_tokens + draft.usage.output_tokens,
                    cost_usd=draft.usage.cost_usd,
                )
            await session.commit()
        record_usage(draft.usage)
        logger.info(
            "chat.answered",
            trace_id=answer.trace_id,
            conversation_id=str(answer.conversation_id),
            seq=answer.seq,
            latency_ms=latency_ms,
            finish_reason=answer.finish_reason,
            condensed=bool(turn.history),
            history_messages=history_size,
            tokens=draft.usage.input_tokens + draft.usage.output_tokens,
            cost_usd=draft.usage.cost_usd if draft.usage.model else 0,
        )
        return answer

    async def _keep_partial(
        self, turn: PreparedTurn, draft: _Draft, started: float, reason: str
    ) -> None:
        """A stream that stopped early: keep the text generated so far as the answer, or, with
        no text at all, drop the question, so retrying it does not leave it twice."""
        if not draft.text:
            await self._forget(turn.question)
            return
        draft.finish_reason = reason
        await self._save_answer(turn, draft, started)

    async def _forget(self, question: Message) -> None:
        async with self._database.session() as session:
            await MessageRepository(session).delete(await session.merge(question))
            await session.commit()


def _graph_input(turn: PreparedTurn, shaped: ShapedHistory) -> ChatState:
    return {"question": turn.question.content, "history": shaped.messages}


def as_chat_message(message: Message) -> BaseMessage:
    if message.role == MessageRole.HUMAN:
        return HumanMessage(message.content)
    return AIMessage(message.content)


def as_source(source: ScoredChunk) -> dict[str, Any]:
    """The shape stored in `messages.sources` and shown as a source chip."""
    text = " ".join(source.chunk.text.split())
    snippet = text if len(text) <= SNIPPET_LENGTH else text[: SNIPPET_LENGTH - 1] + "…"
    return {
        "chunk_id": source.chunk.id,
        "page": source.chunk.page,
        "score": round(source.score, 4),
        "snippet": snippet,
    }
