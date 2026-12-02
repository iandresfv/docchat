import asyncio
import contextlib
from collections.abc import Coroutine
from typing import Any


class StreamTasks:
    """Keeps every stream task referenced (the event loop holds only weak references, and an
    unreferenced task may be garbage-collected mid-answer) and lets shutdown wait for them."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def __len__(self) -> int:
        return len(self._tasks)

    async def drain(self, *, grace_seconds: float) -> None:
        """On shutdown: wait up to `grace_seconds` for the stream tasks, then cancel the rest.
        A cancelled task still saves what it generated."""
        if not self._tasks:
            return
        _, pending = await asyncio.wait(set(self._tasks), timeout=grace_seconds)
        for task in pending:
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(*pending, return_exceptions=True)
