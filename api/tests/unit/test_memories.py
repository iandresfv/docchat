from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from docchat.rag.components.memories import (
    BufferMemory,
    HistoryMessage,
    MemoryInputs,
    Summary,
    SummaryMemory,
    WindowMemory,
)


def history(turns: int) -> list[HistoryMessage]:
    """`turns` complete turns: seq 1, 2, 3… alternating question and answer."""
    items = []
    for turn in range(1, turns + 1):
        items.append(HistoryMessage(2 * turn - 1, HumanMessage(f"question {turn}")))
        items.append(HistoryMessage(2 * turn, AIMessage(f"answer {turn} " + "word " * 40)))
    return items


def summarizer(*replies: str) -> GenericFakeChatModel:
    return GenericFakeChatModel(
        messages=iter(
            AIMessage(
                text, usage_metadata={"input_tokens": 50, "output_tokens": 10, "total_tokens": 60}
            )
            for text in replies
        )
    )


def inputs(
    items: list[HistoryMessage], summary: Summary | None = None, *replies: str
) -> MemoryInputs:
    return MemoryInputs(items, summary or Summary(), summarizer(*replies), "claude-haiku-5-5")


def texts(messages: list[BaseMessage]) -> list[str]:
    return [m.text.split(" ")[0] + " " + m.text.split(" ")[1] for m in messages]


async def test_window_keeps_the_last_six_messages() -> None:
    shaped = await WindowMemory(size=6).shape(inputs(history(5)))

    assert texts(shaped.messages) == [
        "question 3",
        "answer 3",
        "question 4",
        "answer 4",
        "question 5",
        "answer 5",
    ]


async def test_window_never_starts_with_an_answer() -> None:
    items = history(4)[1:]  # an answer without its question at the start

    shaped = await WindowMemory(size=7).shape(inputs(items))

    assert isinstance(shaped.messages[0], HumanMessage)


async def test_buffer_keeps_the_newest_turns_that_fit_the_budget() -> None:
    everything = await BufferMemory(token_budget=100_000).shape(inputs(history(6)))
    trimmed = await BufferMemory(token_budget=150).shape(inputs(history(6)))

    assert len(everything.messages) == 12
    assert 0 < len(trimmed.messages) < 12
    assert isinstance(trimmed.messages[0], HumanMessage)
    assert trimmed.messages[-1].text.startswith("answer 6")


async def test_summary_refreshes_after_turns_four_and_eight_only() -> None:
    memory = SummaryMemory(refresh_every=4, keep_last=2)

    assert [n for n in range(1, 10) if memory.due(history(n))] == [4, 8]


async def test_a_refresh_folds_all_but_the_last_two_messages_into_the_summary() -> None:
    shaped = await SummaryMemory().shape(
        inputs(history(4), None, "They asked about retries [p.1].")
    )

    assert shaped.new_summary == Summary("They asked about retries [p.1].", upto_seq=6)
    first, last = shaped.messages
    assert "<conversation_summary>\nThey asked about retries [p.1]." in first.text
    assert first.text.endswith("question 4") and last.text.startswith("answer 4")
    assert (shaped.usage.input_tokens, shaped.usage.output_tokens) == (50, 10)


async def test_between_refreshes_the_turns_after_the_summary_pass_as_they_are() -> None:
    stored = Summary("Earlier: retries.", upto_seq=6)

    shaped = await SummaryMemory().shape(inputs(history(6), stored))

    assert shaped.new_summary is None and shaped.usage.input_tokens == 0
    assert len(shaped.messages) == 6  # seq 7…12
    assert shaped.messages[0].text.startswith("<conversation_summary>\nEarlier: retries.")
