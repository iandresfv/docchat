"""The vector store in the app's own Postgres (pgvector): no second service, and a PDF's chunks
go away with its row (`ON DELETE CASCADE`).

Cosine distance (`<=>`) through the HNSW index of the `chunks` table; the score returned is the
similarity, 1 - distance, as Pinecone returns it. Blocking calls on the sync engine, like every
`VectorIndex`: the API runs them in a thread, the worker as they are.
"""

from collections.abc import Sequence
from typing import Self
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from docchat.db.models import ChunkRow
from docchat.db.session import create_sync_sessions
from docchat.ports.vector_index import Chunk, ScoredChunk

# Candidates the HNSW scan keeps (pgvector's default is 40); at least the largest fetch_k.
EF_SEARCH = 64


class PgvectorIndex:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    @classmethod
    def connect(cls, database_url: str) -> Self:
        return cls(create_sync_sessions(database_url))

    def upsert(self, chunks: Sequence[Chunk]) -> None:
        if not chunks:
            return
        rows = [_to_row(chunk) for chunk in chunks]
        statement = insert(ChunkRow).values(rows)
        statement = statement.on_conflict_do_update(
            index_elements=[ChunkRow.id],
            set_={
                "content": statement.excluded.content,
                "embedding": statement.excluded.embedding,
                "page": statement.excluded.page,
                "ordinal": statement.excluded.ordinal,
            },
        )
        with self._sessions.begin() as session:
            session.execute(statement)

    def delete_pdf(self, pdf_id: UUID) -> None:
        with self._sessions.begin() as session:
            session.execute(delete(ChunkRow).where(ChunkRow.pdf_id == pdf_id))

    def search(
        self,
        query_embedding: Sequence[float],
        *,
        pdf_id: UUID,
        k: int,
        include_embeddings: bool = False,
    ) -> list[ScoredChunk]:
        distance = ChunkRow.embedding.cosine_distance(list(query_embedding))
        statement = (
            select(ChunkRow, distance.label("distance"))
            .where(ChunkRow.pdf_id == pdf_id)
            .order_by(distance)
            .limit(k)
        )
        with self._sessions.begin() as session:
            # SET LOCAL: for this transaction only, so a pooled connection keeps the default.
            session.execute(text(f"SET LOCAL hnsw.ef_search = {max(EF_SEARCH, k)}"))
            found = session.execute(statement).all()
        return [
            ScoredChunk(_to_chunk(row, include_embeddings), 1 - float(dist)) for row, dist in found
        ]

    def count(self, pdf_id: UUID) -> int:
        with self._sessions() as session:
            total = session.scalar(
                select(func.count()).select_from(ChunkRow).where(ChunkRow.pdf_id == pdf_id)
            )
        return int(total or 0)

    def healthcheck(self) -> bool:
        try:
            with self._sessions() as session:
                session.execute(text("SELECT 1"))
        except Exception:
            return False
        return True


def _to_row(chunk: Chunk) -> dict[str, object]:
    if chunk.embedding is None:
        raise ValueError(f"chunk {chunk.id} has no embedding")
    return {
        "id": chunk.id,
        "pdf_id": chunk.pdf_id,
        "page": chunk.page,
        "ordinal": chunk.ordinal,
        "content": chunk.text,
        "embedding": chunk.embedding,
    }


def _to_chunk(row: ChunkRow, include_embedding: bool) -> Chunk:
    embedding = [float(x) for x in row.embedding] if include_embedding else None
    return Chunk(row.id, row.pdf_id, row.page, row.ordinal, row.content, embedding)
