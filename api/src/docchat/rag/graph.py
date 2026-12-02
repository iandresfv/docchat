"""The chat graph (LangGraph): condense → retrieve → generate.

    START ─┬─ history? ──→ condense ─┐
           └─ first turn ────────────┴→ retrieve → generate → END

Built and compiled once per process. Everything that varies per conversation (the PDF, the
arms) arrives as the run's context, so the graph itself holds no state between runs.
"""

import asyncio
from typing import Any, Literal

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from docchat.observability.metrics import LLM_LATENCY_SECONDS
from docchat.rag.prompts import (
    ANSWER_SYSTEM_PROMPT,
    CONDENSE_SYSTEM_PROMPT,
    answer_prompt,
    condense_prompt,
)
from docchat.rag.state import ChatContext, ChatState
from docchat.rag.usage import TokenUsage

type ChatGraph = CompiledStateGraph[ChatState, ChatContext, ChatState, ChatState]


def first_step(state: ChatState) -> Literal["condense", "retrieve"]:
    """A first question has nothing to resolve against: skip a model call."""
    return "condense" if state.get("history") else "retrieve"


async def condense(state: ChatState, runtime: Runtime[ChatContext]) -> dict[str, Any]:
    ctx = runtime.context
    prompt = condense_prompt(state["question"], state["history"])
    with LLM_LATENCY_SECONDS.labels(ctx.model, "condense").time():
        reply = await ctx.condenser.ainvoke(
            [SystemMessage(CONDENSE_SYSTEM_PROMPT), HumanMessage(prompt)]
        )
    return {
        "standalone_question": reply.text.strip() or state["question"],
        "usage": TokenUsage.of(ctx.model, reply),
    }


async def retrieve(state: ChatState, runtime: Runtime[ChatContext]) -> dict[str, Any]:
    ctx = runtime.context
    query = state.get("standalone_question") or state["question"]
    # Embedding and vector search are blocking SDK calls: off the event loop.
    sources = await asyncio.to_thread(ctx.retriever.retrieve, query, pdf_id=ctx.pdf_id)
    # Streaming runs forward this to the client before the first token; elsewhere a no-op.
    runtime.stream_writer({"sources": sources})
    return {"standalone_question": query, "sources": sources}


async def generate(state: ChatState, runtime: Runtime[ChatContext]) -> dict[str, Any]:
    ctx = runtime.context
    with LLM_LATENCY_SECONDS.labels(ctx.model, "generate").time():
        reply = await ctx.llm.ainvoke(
            [
                SystemMessage(ANSWER_SYSTEM_PROMPT),
                *with_cache_breakpoint(state.get("history", [])),
                HumanMessage(answer_prompt(state["question"], state["sources"])),
            ]
        )
    return {
        "answer": reply.text,
        "finish_reason": reply.response_metadata.get("stop_reason"),
        "usage": TokenUsage.of(ctx.model, reply),
    }


def with_cache_breakpoint(history: list[BaseMessage]) -> list[BaseMessage]:
    """Mark the end of the history as a prompt-cache breakpoint.

    Everything up to it (system prompt and earlier turns) is the same on the next turn, so
    Anthropic serves it from cache at a tenth of the input price; the excerpts and the new
    question come after it, since they change every turn. Below the model's minimum prefix
    (512 tokens on Haiku 5.5) the mark is ignored without an error.
    """
    if not history:
        return []
    last = history[-1]
    block = {"type": "text", "text": last.text, "cache_control": {"type": "ephemeral"}}
    return [*history[:-1], last.model_copy(update={"content": [block]})]


def build_chat_graph() -> ChatGraph:
    graph = StateGraph(ChatState, context_schema=ChatContext)
    graph.add_node("condense", condense)
    graph.add_node("retrieve", retrieve)
    graph.add_node("generate", generate)
    graph.add_conditional_edges(START, first_step)
    graph.add_edge("condense", "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", END)
    return graph.compile()
