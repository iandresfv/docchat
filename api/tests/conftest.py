import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from alembic import command
from docker.errors import DockerException
from fakeredis import FakeAsyncRedis
from fastapi import FastAPI
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import Field

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.adapters.storage.fs_storage import FsStorage
from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.api.resources import Resources
from docchat.core.settings import Settings
from docchat.core.signed_urls import UrlSigner
from docchat.db.base import Base
from docchat.db.session import Database
from docchat.main import create_app
from docchat.migrations import alembic_config
from docchat.ports.task_queue import TaskQueue
from docchat.ports.vector_index import VectorIndex
from docchat.rag.components.registry import ComponentRegistry
from docchat.rag.graph import build_chat_graph
from docchat.services.ingestion_service import IngestionService


@pytest.fixture
def settings() -> Settings:
    # Defaults only: a developer's local .env must not change test results.
    return Settings(_env_file=None)


@pytest.fixture
def redis() -> FakeAsyncRedis:
    return FakeAsyncRedis()


@pytest.fixture
def storage(tmp_path: Path, settings: Settings) -> FsStorage:
    signer = UrlSigner(settings.jwt_secret.get_secret_value())
    return FsStorage(tmp_path / "objects", signer=signer)


class RecordingQueue:
    def __init__(self) -> None:
        self.queued: list[uuid.UUID] = []

    def enqueue_ingestion(self, pdf_id: uuid.UUID) -> str:
        self.queued.append(pdf_id)
        return f"recorded-{pdf_id}"


@pytest.fixture
def index() -> InMemoryIndex:
    return InMemoryIndex()


class FakeAnthropic(BaseChatModel):
    """Answers every prompt with `answer` and reports usage the way ChatAnthropic does; set
    `fail_with` to make it raise instead. Keeps every prompt it received."""

    answer: str = "The document says so [p.1]."
    fail_with: Exception | None = None
    # Streaming: raise `fail_with` after this many tokens, and wait between tokens.
    fail_after_tokens: int | None = None
    token_delay: float = 0.0
    prompts: list[list[BaseMessage]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-anthropic"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.prompts.append(messages)
        if self.fail_with is not None:
            raise self.fail_with
        reply = AIMessage(
            self.answer,
            usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
            response_metadata={"stop_reason": "end_turn"},
        )
        return ChatResult(generations=[ChatGeneration(message=reply)])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        self.prompts.append(messages)
        if self.fail_with is not None and self.fail_after_tokens is None:
            raise self.fail_with
        words = self.answer.split(" ")
        for index, word in enumerate(words):
            if self.fail_with is not None and index == self.fail_after_tokens:
                raise self.fail_with
            time.sleep(self.token_delay)
            text = word if index == len(words) - 1 else word + " "
            yield ChatGenerationChunk(message=AIMessageChunk(content=text))
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
                response_metadata={"stop_reason": "end_turn"},
            )
        )


@pytest.fixture
def chat_model() -> FakeAnthropic:
    return FakeAnthropic()


@pytest.fixture
def registry(
    settings: Settings, index: InMemoryIndex, chat_model: FakeAnthropic
) -> ComponentRegistry:
    # The same fake embeddings (size 8) as the test ingestion, so retrieval finds its chunks.
    return ComponentRegistry(
        settings,
        index=index,
        embeddings=lambda: DeterministicFakeEmbedding(size=8),
        chat_models=lambda arm, max_tokens: chat_model,
    )


@pytest.fixture
def queue() -> TaskQueue:
    return RecordingQueue()


@pytest.fixture
def resources(
    settings: Settings,
    redis: FakeAsyncRedis,
    storage: FsStorage,
    queue: TaskQueue,
    index: InMemoryIndex,
    registry: ComponentRegistry,
) -> Resources:
    # The database pool connects only when a query runs: unit tests never touch it.
    return Resources(
        database=Database(settings.database_url),
        redis=redis,
        storage=storage,
        queue=queue,
        index=index,
        registry=registry,
        graph=build_chat_graph(),
    )


@pytest.fixture
def app(settings: Settings, resources: Resources) -> FastAPI:
    return create_app(settings, resources)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """An HTTP client calling the app in-process. Runs the lifespan, as uvicorn would."""
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield client


# The cluster's image: the tests run against the same Postgres and pgvector versions.
POSTGRES_IMAGE = "pgvector/pgvector:0.8.7-pg18-trixie"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """A throwaway Postgres for the whole run, migrated to the latest revision.

    Started with testcontainers, so it needs Docker; without it, the tests that use it are
    skipped instead of failing.
    """
    from testcontainers.community.postgres import PostgresContainer

    try:
        container = PostgresContainer(POSTGRES_IMAGE, driver="psycopg").start()
    except DockerException as exc:
        pytest.skip(f"needs Docker for a Postgres container: {exc}")
    try:
        url = container.get_connection_url()
        command.upgrade(alembic_config(url), "head")
        yield url
    finally:
        container.stop()


@pytest.fixture
async def database(database_url: str) -> AsyncIterator[Database]:
    """The API's connection pool on the test Postgres; every table is emptied afterwards."""
    db = Database(database_url)
    yield db
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with db.engine.begin() as connection:
        await connection.execute(sa.text(f"TRUNCATE {tables} CASCADE"))
    await db.dispose()


@pytest.fixture
def make_pdf() -> Callable[[Sequence[str]], bytes]:
    return build_pdf


@pytest.fixture
def offline_ingestion() -> Callable[[Settings, VectorIndex], IngestionService]:
    """The real ingestion over `FS_STORAGE_DIR`, with fake embeddings and the given index."""

    def build(settings: Settings, index: VectorIndex) -> IngestionService:
        return IngestionService(
            storage=FsStorage(settings.fs_storage_dir),
            extractor=PypdfExtractor(),
            embeddings=DeterministicFakeEmbedding(size=8),
            index=index,
            settings=settings,
        )

    return build


def build_pdf(pages: Sequence[str]) -> bytes:
    """A minimal valid PDF with one line of Helvetica per page; an empty string is a blank page.

    Written by hand so the tests need no PDF-writing dependency and show exactly what is inside.
    """
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(pages):
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode() if text else b""
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))

    pdf = bytearray(b"%PDF-1.7\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref_at = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref_at,
    )
    return bytes(pdf)
