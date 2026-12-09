import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, status
from sse_starlette import EventSourceResponse, ServerSentEvent

from docchat.api.deps import BudgetServiceDep, ChatServiceDep, CurrentUserId, ResourcesDep
from docchat.api.schemas.common import problems
from docchat.api.schemas.conversations import MessageOut
from docchat.api.schemas.messages import (
    SendMessage,
    SendMessageResponse,
    UsageLimits,
    UsageMe,
    UsagePeriod,
)
from docchat.db.models import Message
from docchat.db.repositories.messages import MessageWithScore
from docchat.db.repositories.usage import UsageTotals
from docchat.observability.metrics import SSE_ACTIVE_STREAMS

# sse-starlette sends a comment line this often, so proxies do not close an idle stream.
PING_SECONDS = 15

router = APIRouter(tags=["messages"])


@router.post(
    "/conversations/{conversation_id}/messages",
    status_code=status.HTTP_201_CREATED,
    responses=problems(404, 409, 422, 429, 503),
)
async def send_message(
    conversation_id: uuid.UUID, body: SendMessage, user_id: CurrentUserId, chat: ChatServiceDep
) -> SendMessageResponse:
    """Answers with the cited answer, its sources, token usage and cost. 409 while the PDF is
    not ready, while another question in the conversation is being answered, or once the
    conversation is full."""
    turn = await chat.ask(user_id, conversation_id, body.content)
    return SendMessageResponse(
        user_message=MessageOut.of(MessageWithScore(turn.question, None)),
        assistant_message=MessageOut.of(MessageWithScore(turn.answer, None)),
    )


@router.post(
    "/conversations/{conversation_id}/messages/stream",
    response_class=EventSourceResponse,
    responses={
        200: {
            "description": "Server-Sent Events: `message_start`, `sources`, `delta`…, `usage`, "
            "`message_end`; or `error` (problem+json) once the stream has started.",
            "content": {"text/event-stream": {}},
        },
        **problems(404, 409, 422, 429),
    },
)
async def stream_message(
    conversation_id: uuid.UUID,
    body: SendMessage,
    user_id: CurrentUserId,
    chat: ChatServiceDep,
    resources: ResourcesDep,
) -> EventSourceResponse:
    """The same turn, streamed. Failures before the stream starts are ordinary problem
    responses; after it, they arrive as an `error` event."""
    turn = await chat.prepare(user_id, conversation_id, body.content)
    queue: asyncio.Queue[tuple[str, Any] | None] = asyncio.Queue()

    async def emit(event: str, data: Any) -> None:
        await queue.put((event, data))

    async def produce() -> None:
        SSE_ACTIVE_STREAMS.inc()
        try:
            await chat.stream(turn, emit)
        finally:
            SSE_ACTIVE_STREAMS.dec()
            queue.put_nowait(None)

    # The answer runs in its own task: a client that goes away cancels it, and it still
    # saves what it generated.
    task = resources.streams.start(produce())
    return EventSourceResponse(_events(queue, task), ping=PING_SECONDS)


async def _events(
    queue: asyncio.Queue[tuple[str, Any] | None], task: asyncio.Task[None]
) -> AsyncIterator[ServerSentEvent]:
    event_id = 0
    try:
        while (item := await queue.get()) is not None:
            event, data = item
            if isinstance(data, Message):
                data = {
                    "assistant_message": MessageOut.of(MessageWithScore(data, None)).model_dump(
                        mode="json"
                    )
                }
            event_id += 1  # monotonically increasing per stream; there is no resume
            yield ServerSentEvent(json.dumps(data), event=event, id=str(event_id))
    finally:
        # Reached when the stream ends or the client disconnects; a no-op on a finished task.
        task.cancel()


@router.get("/usage/me", tags=["usage"])
async def my_usage(user_id: CurrentUserId, budget: BudgetServiceDep) -> UsageMe:
    """Tokens, answers and cost today and this month (UTC)."""
    report = await budget.usage(user_id)
    return UsageMe(
        today=_period(report.today),
        month=_period(report.month),
        limits=UsageLimits(daily_tokens=report.daily_token_limit),
    )


def _period(totals: UsageTotals) -> UsagePeriod:
    return UsagePeriod(
        tokens=totals.tokens, cost_usd=round(totals.cost_usd, 6), messages=totals.messages
    )
