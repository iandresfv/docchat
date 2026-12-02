"""Whole answers, graded by a model against the golden set.

Each question runs through the real chat graph (first turn, the chosen arms) over the
in-memory corpus; a judge model then scores two things from 0 to 1:

- faithfulness: every claim in the answer is supported by the excerpts it was given;
- relevancy: the answer addresses the question and agrees with the reference answer.

With tracing on, every run is a Langfuse trace in one session per evaluation, carrying both
scores, so runs of different arms compare side by side.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from docchat.core.settings import Settings
from docchat.evals.corpus import EVAL_PDF_ID, GoldenItem, mean
from docchat.observability.langfuse import Tracer, TurnTrace
from docchat.rag.components.llms import build_chat_model
from docchat.rag.components.registry import ComponentRegistry
from docchat.rag.graph import ChatGraph
from docchat.rag.state import ChatContext
from docchat.rag.usage import TokenUsage

JUDGE_ARM = "haiku-5-5"
EVAL_USER = uuid.UUID("00000000-0000-4000-8000-00000000e7a1")

JUDGE_PROMPT = """You grade answers produced by a question-answering system over a PDF.

You get the question, the excerpts the system retrieved, its answer, and a reference answer
written by a person. Score from 0.0 to 1.0:

- faithfulness: the share of the answer's claims that the excerpts support. An answer that says
  the excerpts do not contain the information is faithful when that is true.
- relevancy: how well the answer addresses the question and agrees with the reference. Wording
  does not matter; missing or wrong facts do.

Give a one-sentence reason."""


class Verdict(BaseModel):
    faithfulness: float = Field(ge=0, le=1)
    relevancy: float = Field(ge=0, le=1)
    reason: str


@dataclass(frozen=True, slots=True)
class Graded:
    item: GoldenItem
    answer: str
    verdict: Verdict
    usage: TokenUsage


@dataclass(frozen=True, slots=True)
class JudgeReport:
    llm: str
    retriever: str
    graded: list[Graded]

    @property
    def faithfulness(self) -> float:
        return mean([g.verdict.faithfulness for g in self.graded])

    @property
    def relevancy(self) -> float:
        return mean([g.verdict.relevancy for g in self.graded])

    @property
    def cost_usd(self) -> float:
        return sum(g.usage.cost_usd for g in self.graded if g.usage.model)


async def judge(
    settings: Settings,
    registry: ComponentRegistry,
    graph: ChatGraph,
    golden: Sequence[GoldenItem],
    *,
    llm: str,
    retriever: str,
    tracer: Tracer,
) -> JudgeReport:
    judge_model = build_chat_model(settings, JUDGE_ARM, max_tokens=400).with_structured_output(
        Verdict, include_raw=True
    )
    context = ChatContext(
        pdf_id=EVAL_PDF_ID,
        model=registry.model_name(llm),
        llm=registry.llm(llm),
        condenser=registry.condenser(llm),
        retriever=registry.retriever(retriever),
    )
    session = uuid.uuid4()
    graded = []
    for item in golden:
        trace_id = tracer.trace_id(uuid.uuid4())
        trace = (
            TurnTrace(
                trace_id,
                EVAL_USER,
                session,
                {"llm": llm, "retriever": retriever, "memory": "none"},
                {"eval": "judge", "item": item.id},
            )
            if trace_id
            else None
        )
        with tracer.turn(trace) as callbacks:
            state = await graph.ainvoke(
                {"question": item.question, "history": []},
                context=context,
                config={"callbacks": callbacks},
            )
        excerpts = "\n\n".join(f"[p.{s.chunk.page}] {s.chunk.text}" for s in state["sources"])
        result = cast(
            dict[str, Any],
            await judge_model.ainvoke(
                [
                    SystemMessage(JUDGE_PROMPT),
                    HumanMessage(
                        f"<question>{item.question}</question>\n<excerpts>\n{excerpts}\n</excerpts>\n"
                        f"<answer>{state['answer']}</answer>\n<reference>{item.reference}</reference>"
                    ),
                ]
            ),
        )
        verdict: Verdict = result["parsed"]
        usage = state["usage"] + TokenUsage.of(registry.model_name(JUDGE_ARM), result["raw"])
        for name in ("faithfulness", "relevancy"):
            tracer.evaluate(
                trace_id=trace_id, name=name, value=getattr(verdict, name), comment=verdict.reason
            )
        graded.append(Graded(item, state["answer"], verdict, usage))
    tracer.flush()
    return JudgeReport(llm, retriever, graded)
