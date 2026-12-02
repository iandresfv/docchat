"""Integration tests: a real Postgres (testcontainers) and the app's own adapters, with fake
embeddings and an in-memory vector index in place of the paid services."""

import io
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from sqlalchemy import select

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.adapters.storage.fs_storage import FsStorage
from docchat.core.settings import Settings
from docchat.db.models import Pdf, PdfStatus, User
from docchat.db.repositories.pdf_status import PdfStatusRepository
from docchat.db.session import Database, create_sync_sessions
from docchat.ports.vector_index import VectorIndex
from docchat.services.ingestion_service import IngestionService

WORKER_EMAIL = "worker@example.com"


@pytest.fixture(autouse=True)
async def empty_tables_after_each_test(database: Database) -> AsyncIterator[None]:
    yield  # the `database` fixture truncates every table on teardown


@pytest.fixture
def worker_settings(database_url: str, tmp_path: Path) -> Settings:
    # Selection off: conversations get the default arms, which the tests rely on; the
    # selection tests turn it back on.
    return Settings(
        _env_file=None,
        database_url=database_url,
        fs_storage_dir=tmp_path / "storage",
        selection_enabled=False,
    )


@pytest.fixture
def statuses(database_url: str) -> PdfStatusRepository:
    return PdfStatusRepository(create_sync_sessions(database_url))


type MakeIngestion = Callable[[VectorIndex], IngestionService]


@pytest.fixture
def make_ingestion(worker_settings: Settings, statuses: PdfStatusRepository) -> MakeIngestion:
    """The worker's ingestion over the test database, with fake embeddings and `index`."""

    def build(index: VectorIndex) -> IngestionService:
        return IngestionService(
            storage=FsStorage(worker_settings.fs_storage_dir),
            extractor=PypdfExtractor(),
            embeddings=DeterministicFakeEmbedding(size=8),
            index=index,
            settings=worker_settings,
            statuses=statuses,
        )

    return build


type UploadedPdf = Callable[[bytes], uuid.UUID]


@pytest.fixture
def uploaded_pdf(worker_settings: Settings, database_url: str) -> UploadedPdf:
    """A PDF as an upload leaves it: stored, with a `pending` row owned by a test account."""
    sessions = create_sync_sessions(database_url)

    def upload(content: bytes) -> uuid.UUID:
        with sessions.begin() as session:
            user = session.scalar(select(User).where(User.email == WORKER_EMAIL))
            if user is None:
                user = User(email=WORKER_EMAIL, password_hash="unused")
                session.add(user)
                session.flush()
            pdf_id = uuid.uuid4()
            key = f"pdfs/{user.id}/{pdf_id}.pdf"
            FsStorage(worker_settings.fs_storage_dir).put(
                key, io.BytesIO(content), content_type="application/pdf", size=len(content)
            )
            session.add(
                Pdf(
                    id=pdf_id,
                    user_id=user.id,
                    name="doc.pdf",
                    storage_key=key,
                    size_bytes=len(content),
                    status=PdfStatus.PENDING,
                )
            )
        return pdf_id

    return upload


def pdf_row(database_url: str, pdf_id: uuid.UUID) -> Pdf | None:
    with create_sync_sessions(database_url)() as session:
        return session.get(Pdf, pdf_id)
