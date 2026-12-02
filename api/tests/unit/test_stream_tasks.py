import asyncio

from docchat.api.streams import StreamTasks


async def test_tasks_are_kept_until_done_and_drain_cancels_the_slow_ones() -> None:
    streams = StreamTasks()
    cancelled = asyncio.Event()

    async def quick() -> None:
        await asyncio.sleep(0)

    async def slow() -> None:
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    streams.start(quick())
    streams.start(slow())
    assert len(streams) == 2

    await streams.drain(grace_seconds=0.05)

    assert cancelled.is_set()
    assert len(streams) == 0
