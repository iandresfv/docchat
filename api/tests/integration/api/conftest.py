"""HTTP tests against a real Postgres: the app as uvicorn runs it, minus the network."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx
import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.adapters.queue.inline_queue import InlineQueue
from docchat.adapters.storage.fs_storage import FsStorage
from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.settings import Settings
from docchat.core.signed_urls import UrlSigner
from docchat.db.repositories.pdf_status import PdfStatusRepository
from docchat.ports.task_queue import TaskQueue
from docchat.services.ingestion_service import IngestionService

PASSWORD = "a long enough password"


@pytest.fixture
def settings(worker_settings: Settings) -> Settings:
    return worker_settings


@pytest.fixture
def storage(settings: Settings) -> FsStorage:
    """One directory for the API and the inline worker, as the cluster shares one bucket."""
    signer = UrlSigner(settings.jwt_secret.get_secret_value())
    return FsStorage(settings.fs_storage_dir, signer=signer)


@pytest.fixture
def queue(
    storage: FsStorage,
    index: InMemoryIndex,
    settings: Settings,
    statuses: PdfStatusRepository,
) -> TaskQueue:
    """Runs the real ingestion (fake embeddings) at once, as if a worker took the task."""
    ingestion = IngestionService(
        storage=storage,
        extractor=PypdfExtractor(),
        embeddings=DeterministicFakeEmbedding(size=8),
        index=index,
        settings=settings,
        statuses=statuses,
    )
    return InlineQueue(ingestion.ingest, ingestion.fail)


@dataclass(frozen=True)
class Account:
    email: str
    access_token: str
    refresh_token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}


type SignUp = Callable[[str], Awaitable[Account]]


@pytest.fixture
def sign_up(client: httpx.AsyncClient) -> SignUp:
    """Create an account and return its tokens. The client keeps no cookie between calls."""

    async def create(email: str) -> Account:
        response = await client.post(
            "/api/v1/auth/signup", json={"email": email, "password": PASSWORD}
        )
        assert response.status_code == 201, response.text
        refresh = response.cookies["docchat_refresh"]
        client.cookies.clear()
        return Account(email, response.json()["access_token"], refresh)

    return create
