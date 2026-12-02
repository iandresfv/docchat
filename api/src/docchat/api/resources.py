"""What the API process keeps for its whole life: connection pools and clients.

Built once by `create_app` (building connects to nothing) and closed by the lifespan when the
server stops. Tests build their own and pass it in.
"""

import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from redis.asyncio import Redis
from starlette.concurrency import run_in_threadpool

from docchat.api.streams import StreamTasks
from docchat.core.settings import Settings
from docchat.db.session import Database
from docchat.observability.langfuse import Tracer
from docchat.ports.object_storage import ObjectStorage
from docchat.ports.task_queue import TaskQueue
from docchat.ports.vector_index import VectorIndex
from docchat.rag.components.registry import ComponentRegistry
from docchat.rag.graph import ChatGraph, build_chat_graph
from docchat.wiring import build_registry, build_storage, build_task_queue, build_vector_index

ReadinessCheck = Callable[[], Awaitable[bool]]
# Within the pod's termination grace period (30 s) after the preStop sleep.
STREAM_DRAIN_SECONDS = 20.0


@dataclass(slots=True)
class Resources:
    database: Database
    redis: Redis
    storage: ObjectStorage
    queue: TaskQueue
    index: VectorIndex
    registry: ComponentRegistry
    graph: ChatGraph
    streams: StreamTasks = field(default_factory=StreamTasks)
    tracer: Tracer = field(default_factory=Tracer)
    # The selection policy's randomness; tests pass a seeded one.
    rng: random.Random = field(default_factory=random.Random)

    @classmethod
    def from_settings(cls, settings: Settings) -> "Resources":
        index = build_vector_index(settings)
        return cls(
            database=Database(settings.database_url),
            # Short timeouts: rate limiting fails open, and it should give up fast.
            redis=Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1),
            storage=build_storage(settings),
            queue=build_task_queue(settings),
            index=index,
            registry=build_registry(settings, index),
            graph=build_chat_graph(),
            tracer=Tracer.from_settings(settings),
        )

    def readiness_checks(self) -> dict[str, ReadinessCheck]:
        return {
            "postgres": self.database.healthcheck,
            "redis": self._redis_answers,
            "storage": self._storage_answers,
            "vector_index": self._index_answers,
        }

    async def aclose(self) -> None:
        # Stream tasks get a few seconds to save their partial answers before the pools they
        # write with close.
        await self.streams.drain(grace_seconds=STREAM_DRAIN_SECONDS)
        await self.database.dispose()
        await self.redis.aclose()
        await self.tracer.aclose()

    async def _redis_answers(self) -> bool:
        return bool(await self.redis.ping())

    async def _storage_answers(self) -> bool:
        # boto3 blocks: in the threadpool, so a slow S3 never stalls the event loop.
        return await run_in_threadpool(self.storage.healthcheck)

    async def _index_answers(self) -> bool:
        return await run_in_threadpool(self.index.healthcheck)
