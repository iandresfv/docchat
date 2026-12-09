import io
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.adapters.queue.inline_queue import InlineQueue
from docchat.adapters.storage.fs_storage import FsStorage
from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.errors import (
    NotFound,
    PdfTooLarge,
    PdfUnreadable,
    UnsupportedMediaType,
    UpstreamUnavailable,
)
from docchat.core.settings import Settings
from docchat.core.signed_urls import UrlSigner
from docchat.db.models import Conversation, PdfStatus, User
from docchat.db.repositories.pdfs import PdfRepository
from docchat.db.repositories.usage import UsageRepository
from docchat.db.session import Database
from docchat.ports.task_queue import TaskQueue
from docchat.services.ingestion_service import IngestionService
from docchat.services.pdf_service import PdfService

from .conftest import MakeIngestion

type MakePdf = Callable[[Sequence[str]], bytes]


def inline(ingestion: IngestionService) -> InlineQueue:
    return InlineQueue(ingestion.ingest, ingestion.fail)


def stored_files(settings: Settings) -> list[Path]:
    return list(Path(settings.fs_storage_dir).rglob("*.pdf"))


async def pages_today(session: AsyncSession, user_id: uuid.UUID) -> int:
    day = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return await UsageRepository(session).pages_since(day, user_id=user_id)


class DownQueue:
    def enqueue_ingestion(self, pdf_id: uuid.UUID) -> str:
        raise UpstreamUnavailable("The task queue is unreachable.")


@pytest.fixture
async def session(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


@pytest.fixture
async def owner(session: AsyncSession) -> uuid.UUID:
    user = User(email="ana@example.com", password_hash="unused")
    session.add(user)
    await session.commit()
    return user.id


@pytest.fixture
def index() -> InMemoryIndex:
    return InMemoryIndex()


@pytest.fixture
def storage(worker_settings: Settings) -> FsStorage:
    signer = UrlSigner(worker_settings.jwt_secret.get_secret_value())
    return FsStorage(worker_settings.fs_storage_dir, signer=signer)


@pytest.fixture
def make_service(
    session: AsyncSession,
    storage: FsStorage,
    index: InMemoryIndex,
    worker_settings: Settings,
    make_ingestion: MakeIngestion,
) -> Callable[..., PdfService]:
    def build(queue: TaskQueue | None = None, **overrides: object) -> PdfService:
        settings = worker_settings.model_copy(update=overrides)
        return PdfService(
            session=session,
            pdfs=PdfRepository(session),
            usage=UsageRepository(session),
            storage=storage,
            extractor=PypdfExtractor(),
            queue=queue or inline(make_ingestion(index)),
            index=index,
            settings=settings,
        )

    return build


async def upload(service: PdfService, owner: uuid.UUID, content: bytes, name: str = "a.pdf"):  # type: ignore[no-untyped-def]
    return await service.upload(owner, filename=name, file=io.BytesIO(content), size=len(content))


async def test_upload_stores_records_and_queues_and_the_worker_finishes_it(
    make_service: Callable[..., PdfService],
    owner: uuid.UUID,
    make_pdf: MakePdf,
    session: AsyncSession,
    index: InMemoryIndex,
) -> None:
    service = make_service()

    listing = await upload(service, owner, make_pdf(["One.", "Two."]), name="../../etc/Report.pdf")

    assert listing.pdf.status == PdfStatus.PENDING  # as returned: the client polls from here
    assert listing.pdf.name == "Report.pdf"
    assert listing.pdf.storage_key == f"pdfs/{owner}/{listing.pdf.id}.pdf"
    await session.refresh(listing.pdf)
    assert listing.pdf.status == PdfStatus.READY  # the inline queue ran the ingestion
    assert index.count(listing.pdf.id) == 2


async def test_upload_refuses_what_is_not_a_pdf_before_storing_anything(
    make_service: Callable[..., PdfService], owner: uuid.UUID, worker_settings: Settings
) -> None:
    with pytest.raises(UnsupportedMediaType):
        await upload(make_service(), owner, b"<html>not a pdf</html>")
    with pytest.raises(PdfUnreadable):
        await upload(make_service(), owner, b"%PDF-1.7 truncated")

    assert stored_files(worker_settings) == []


async def test_upload_refuses_more_pages_than_the_limit(
    make_service: Callable[..., PdfService], owner: uuid.UUID, make_pdf: MakePdf
) -> None:
    with pytest.raises(PdfTooLarge, match="3 pages; the limit is 2"):
        await upload(make_service(max_pdf_pages=2), owner, make_pdf(["1", "2", "3"]))


async def test_an_unreachable_queue_undoes_the_upload(
    make_service: Callable[..., PdfService],
    owner: uuid.UUID,
    make_pdf: MakePdf,
    worker_settings: Settings,
    session: AsyncSession,
) -> None:
    service = make_service(queue=DownQueue())

    with pytest.raises(UpstreamUnavailable):
        await upload(service, owner, make_pdf(["One."]))

    assert (await service.list(owner, limit=10, offset=0, status=None))[1] == 0
    assert stored_files(worker_settings) == []
    assert await pages_today(session, owner) == 0


async def test_a_failed_ingestion_gives_its_pages_back_and_a_ready_one_keeps_them(
    make_service: Callable[..., PdfService],
    owner: uuid.UUID,
    make_pdf: MakePdf,
    session: AsyncSession,
    make_ingestion: MakeIngestion,
    index: InMemoryIndex,
) -> None:
    service = make_service()
    await upload(service, owner, make_pdf(["One.", "Two."]))
    failed = (await upload(service, owner, make_pdf(["", "", ""]))).pdf  # no text: fails

    await session.refresh(failed)
    assert failed.status == PdfStatus.FAILED
    assert await pages_today(session, owner) == 2
    # Failing again, after an operator's `docchat reingest`, gives nothing more back.
    make_ingestion(index).fail(failed.id, PdfUnreadable("again"))
    assert await pages_today(session, owner) == 2
    # The day's limit sees the refund: two more pages fit under a limit of four.
    await upload(make_service(user_daily_pages=4), owner, make_pdf(["Three.", "Four."]))


async def test_get_returns_a_working_download_link_and_hides_other_users_pdfs(
    make_service: Callable[..., PdfService],
    owner: uuid.UUID,
    make_pdf: MakePdf,
    storage: FsStorage,
    session: AsyncSession,
) -> None:
    service = make_service()
    pdf = (await upload(service, owner, make_pdf(["One."]), name="Report.pdf")).pdf
    stranger = User(email="bob@example.com", password_hash="unused")
    session.add(stranger)
    await session.commit()

    detail = await service.get(owner, pdf.id)

    assert detail.download_url.startswith(f"/api/v1/files/pdfs/{owner}/{pdf.id}.pdf?expires=")
    assert "filename=Report.pdf" in detail.download_url
    with pytest.raises(NotFound):
        await service.get(stranger.id, pdf.id)


async def test_list_pages_newest_first_filters_by_status_and_counts_conversations(
    make_service: Callable[..., PdfService],
    owner: uuid.UUID,
    make_pdf: MakePdf,
    session: AsyncSession,
) -> None:
    service = make_service()
    ready = [(await upload(service, owner, make_pdf([f"Doc {i}."]))).pdf for i in range(3)]
    failed = (await upload(service, owner, make_pdf([""]))).pdf  # no text: ingestion fails
    session.add(
        Conversation(
            pdf_id=ready[0].id, user_id=owner, title="c", llm="l", retriever="r", memory="m"
        )
    )
    await session.commit()

    page, total = await service.list(owner, limit=2, offset=0, status=None)
    only_ready, ready_total = await service.list(owner, limit=10, offset=0, status=PdfStatus.READY)
    only_failed, _ = await service.list(owner, limit=10, offset=0, status=PdfStatus.FAILED)

    assert total == 4 and [p.pdf.id for p in page] == [failed.id, ready[2].id]
    assert ready_total == 3
    assert {p.pdf.id: p.conversation_count for p in only_ready}[ready[0].id] == 1
    assert [p.pdf.id for p in only_failed] == [failed.id]


async def test_delete_removes_the_vectors_the_file_and_the_rows(
    make_service: Callable[..., PdfService],
    owner: uuid.UUID,
    make_pdf: MakePdf,
    index: InMemoryIndex,
    storage: FsStorage,
) -> None:
    service = make_service()
    pdf = (await upload(service, owner, make_pdf(["One.", "Two."]))).pdf

    await service.delete(owner, pdf.id)

    assert index.count(pdf.id) == 0
    with pytest.raises(NotFound), storage.open(pdf.storage_key):
        pass
    with pytest.raises(NotFound):
        await service.get(owner, pdf.id)
