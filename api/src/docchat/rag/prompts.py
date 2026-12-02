"""Prompts. Kept apart from the code that sends them, so a change to the wording is its own diff."""

from collections.abc import Sequence

from langchain_core.messages import BaseMessage, HumanMessage

from docchat.ports.vector_index import ScoredChunk

ANSWER_SYSTEM_PROMPT = """\
You answer questions about one PDF using only the excerpts in the user's last message. Each \
excerpt starts with the page it comes from, written as [p.N]. Earlier messages are the \
conversation so far: use them to understand the question, not as a source.

- Cite the page of every claim inline as [p.N], using only pages that appear in the excerpts.
- If the excerpts do not contain the answer, say that the document does not cover it; do not \
fill the gap with outside knowledge.
- Answer in the language of the question, briefly."""

CONDENSE_SYSTEM_PROMPT = """\
You rewrite a follow-up question so it can be understood without the conversation before it: \
replace pronouns and references ("it", "that chapter", "the second one") with what they refer \
to. Keep the language and the intent of the question. If it already stands alone, return it \
unchanged. Reply with the question only: no preamble, no answer."""


SUMMARY_SYSTEM_PROMPT = """\
You keep a running summary of a conversation about one PDF. Merge the previous summary (if any) \
with the new turns into one short summary: what the user asked, what the answers established \
(keep the [p.N] page references), and anything the user may refer back to. At most 150 words, \
in the language of the conversation. Reply with the summary only."""


def answer_prompt(question: str, sources: Sequence[ScoredChunk]) -> str:
    excerpts = "\n\n".join(f"[p.{source.chunk.page}] {source.chunk.text}" for source in sources)
    return f"<excerpts>\n{excerpts}\n</excerpts>\n\nQuestion: {question}"


def condense_prompt(question: str, history: Sequence[BaseMessage]) -> str:
    turns = "\n".join(
        f"{'User' if isinstance(message, HumanMessage) else 'Assistant'}: {message.text}"
        for message in history
    )
    return f"<conversation>\n{turns}\n</conversation>\n\nFollow-up question: {question}"


def summary_prompt(previous: str | None, turns: Sequence[BaseMessage]) -> str:
    transcript = "\n".join(
        f"{'User' if isinstance(message, HumanMessage) else 'Assistant'}: {message.text}"
        for message in turns
    )
    earlier = previous or "(none yet)"
    return (
        f"<previous_summary>\n{earlier}\n</previous_summary>\n\n"
        f"<new_turns>\n{transcript}\n</new_turns>"
    )
