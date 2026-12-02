import uuid
from unittest.mock import AsyncMock, MagicMock

from docchat.core.settings import Settings
from docchat.observability.langfuse import Tracer

ANSWER = uuid.UUID("00000000-0000-4000-8000-000000000001")


def test_without_keys_tracing_is_off_and_every_call_a_no_op() -> None:
    tracer = Tracer.from_settings(Settings(_env_file=None, langfuse_enabled=True))

    assert not tracer.enabled and tracer.trace_id(ANSWER) is None
    with tracer.turn(None) as callbacks:
        assert callbacks == []
    tracer.score(trace_id="t", message_id=ANSWER, value=1, comment=None)


def test_the_trace_id_derives_from_the_answer() -> None:
    tracer = Tracer(MagicMock())

    trace_id = tracer.trace_id(ANSWER)

    assert trace_id == tracer.trace_id(ANSWER) and len(trace_id or "") == 32


async def test_a_thumb_lands_on_the_answers_trace_with_one_id_per_message() -> None:
    client = MagicMock()
    client.async_api.scores.delete = AsyncMock()
    tracer = Tracer(client)

    tracer.score(trace_id="abc", message_id=ANSWER, value=-1, comment="vague")
    await tracer.unscore(ANSWER)

    client.create_score.assert_called_once_with(
        name="thumbs",
        value=-1.0,
        trace_id="abc",
        score_id=f"thumbs-{ANSWER}",
        data_type="NUMERIC",
        comment="vague",
    )
    client.async_api.scores.delete.assert_awaited_once_with(f"thumbs-{ANSWER}")
