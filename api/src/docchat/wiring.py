"""Builds the concrete adapters and services from the settings.

Shared by every composition root: the API's `Resources`, the CLI and the worker. Nothing else
chooses an implementation.
"""

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.adapters.queue.celery_queue import CeleryQueue
from docchat.adapters.storage.fs_storage import FsStorage
from docchat.adapters.storage.s3_storage import S3Storage
from docchat.adapters.vector.pgvector_index import PgvectorIndex
from docchat.adapters.vector.pinecone_index import PineconeIndex
from docchat.core.settings import Settings, require_secret
from docchat.core.signed_urls import UrlSigner
from docchat.db.repositories.pdf_status import PdfStatusRepository
from docchat.db.session import create_sync_sessions
from docchat.ports.object_storage import ObjectStorage
from docchat.ports.task_queue import TaskQueue
from docchat.ports.vector_index import VectorIndex
from docchat.rag.components.registry import ComponentRegistry, build_embeddings
from docchat.services.ingestion_service import IngestionService
from docchat.worker.celery_app import create_celery_app


def build_storage(settings: Settings) -> ObjectStorage:
    if settings.storage_backend == "s3":
        return S3Storage.connect(
            endpoint_url=settings.s3_endpoint_url,
            public_endpoint_url=settings.s3_public_endpoint_url,
            region=settings.s3_region,
            access_key_id=require_secret(settings.s3_access_key_id, "S3_ACCESS_KEY_ID"),
            secret_access_key=require_secret(settings.s3_secret_access_key, "S3_SECRET_ACCESS_KEY"),
            bucket=settings.s3_bucket,
        )
    signer = UrlSigner(settings.jwt_secret.get_secret_value())
    return FsStorage(settings.fs_storage_dir, signer=signer)


def build_vector_index(settings: Settings) -> VectorIndex:
    if settings.vector_store == "pgvector":
        return PgvectorIndex.connect(settings.database_url)
    return PineconeIndex.connect(
        api_key=settings.pinecone_api_key,
        index_name=settings.pinecone_index_name,
    )


def build_ingestion_service(settings: Settings) -> IngestionService:
    return IngestionService(
        storage=build_storage(settings),
        extractor=PypdfExtractor(),
        embeddings=build_embeddings(settings),
        index=build_vector_index(settings),
        settings=settings,
        statuses=PdfStatusRepository(create_sync_sessions(settings.database_url)),
    )


def build_registry(settings: Settings, index: VectorIndex) -> ComponentRegistry:
    return ComponentRegistry(settings, index=index, embeddings=lambda: build_embeddings(settings))


def build_task_queue(settings: Settings) -> TaskQueue:
    return CeleryQueue(create_celery_app(settings))
