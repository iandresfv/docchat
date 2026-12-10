"""The persistence model. The API's Pydantic schemas are the transport model, and nothing sits
between them."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from docchat.db.base import Base

# The chunks table's vector column; must equal EMBEDDING_DIMENSIONS when VECTOR_STORE=pgvector.
CHUNK_EMBEDDING_DIMENSIONS = 1024


class PdfStatus(enum.StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class MessageRole(enum.StrEnum):
    HUMAN = "human"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class IdentityProvider(enum.StrEnum):
    GOOGLE = "google"
    GITHUB = "github"


def _enum(enum_class: type[enum.StrEnum], name: str) -> Enum:
    # A Postgres ENUM type that stores the values ("ready"), not the member names ("READY").
    return Enum(enum_class, name=name, values_callable=lambda e: [m.value for m in e])


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # citext: compared case-insensitively, so "Ana@x.com" and "ana@x.com" are one account.
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    # True once an identity provider has vouched for the address; a password sign-up never is.
    email_verified: Mapped[bool] = mapped_column(server_default=false())
    # Null for an account that signs in only through an identity provider.
    password_hash: Mapped[str | None]
    # Profile, as the provider last reported it. The picture is its URL, never the image.
    name: Mapped[str | None]
    avatar_url: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_login_at: Mapped[datetime | None]


class UserIdentity(Base):
    """A user's account at an identity provider.

    The provider's own id for the account (`subject`) is the key, not the email: an address can
    change hands, the id cannot. One user may hold an identity at each provider.
    """

    __tablename__ = "user_identities"
    __table_args__ = (UniqueConstraint("provider", "subject"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[IdentityProvider] = mapped_column(_enum(IdentityProvider, "identity_provider"))
    # Google's `sub` claim, GitHub's numeric user id.
    subject: Mapped[str]
    # The address the provider reported at the last sign-in.
    email: Mapped[str] = mapped_column(CITEXT)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_login_at: Mapped[datetime | None]


class RefreshToken(Base):
    """An opaque refresh token, stored only as its sha256.

    Every token issued from one sign-in shares a `family_id`. Refreshing revokes the presented
    token and issues the next one; presenting a revoked token again means it leaked, and the
    whole family is revoked.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Pdf(Base):
    __tablename__ = "pdfs"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str]
    storage_key: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    page_count: Mapped[int | None]
    chunk_count: Mapped[int | None]
    status: Mapped[PdfStatus] = mapped_column(
        _enum(PdfStatus, "pdf_status"), default=PdfStatus.PENDING
    )
    error: Mapped[str | None]
    # The reason in `error` as an `ErrorCode`, with its numbers: a client words it from these.
    error_code: Mapped[str | None]
    error_params: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    ingested_at: Mapped[datetime | None]


class Conversation(Base):
    """A chat about one PDF. Its three component arms are chosen once, at creation."""

    __tablename__ = "conversations"
    __table_args__ = (Index(None, "pdf_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pdf_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pdfs.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str]
    llm: Mapped[str]
    retriever: Mapped[str]
    memory: Mapped[str]
    # True when the user chose the arms: such conversations stay out of the experiment summary.
    pinned: Mapped[bool] = mapped_column(default=False)
    # The `summary` memory's rolling summary, covering messages up to `summary_upto_seq`.
    summary: Mapped[str | None]
    summary_upto_seq: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("conversation_id", "seq"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    # 1, 2, 3… within the conversation: the order, and a guard against two writers racing.
    seq: Mapped[int]
    role: Mapped[MessageRole] = mapped_column(_enum(MessageRole, "message_role"))
    content: Mapped[str]
    sources: Mapped[list[dict[str, Any]] | None]  # [{chunk_id, page, score, snippet}]
    usage: Mapped[dict[str, Any] | None]  # {model, input_tokens, …, cost_usd}
    latency_ms: Mapped[int | None]
    trace_id: Mapped[str | None]
    finish_reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Score(Base):
    """A thumbs up (1) or down (-1) on an assistant message; one per user and message."""

    __tablename__ = "scores"
    __table_args__ = (
        UniqueConstraint("message_id", "user_id"),
        CheckConstraint("value IN (-1, 1)", name="value_is_thumb"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    # Repeated from the message so the experiment summary groups without another join.
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    value: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class UsageKind(enum.StrEnum):
    ANSWER = "answer"  # one answer: its tokens and what they cost
    INGESTION = "ingestion"  # one accepted upload: its pages


class UsageEvent(Base):
    """What was spent, kept apart from what a user can delete. The budgets are sums over this
    table, so deleting a conversation, a PDF or the account gives nothing back. Rows are only
    ever added: a failed ingestion is given back by a second row with the pages negated."""

    __tablename__ = "usage_events"
    __table_args__ = (
        Index(None, "user_id", "created_at"),
        Index(None, "kind", "created_at"),
        Index(None, "pdf_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Null once the account is deleted: what it spent still counts towards the global caps.
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # The PDF an ingestion row charged for, so a failure can give its pages back. Null for
    # answers, and once the PDF is deleted.
    pdf_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pdfs.id", ondelete="SET NULL"))
    kind: Mapped[UsageKind] = mapped_column(_enum(UsageKind, "usage_kind"))
    tokens: Mapped[int] = mapped_column(server_default="0")
    pages: Mapped[int] = mapped_column(server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ChunkRow(Base):
    """A chunk with its embedding, for the pgvector adapter. Created whichever store is in use:
    one schema everywhere is cheaper than a conditional migration."""

    __tablename__ = "chunks"
    __table_args__ = (
        # HNSW: approximate nearest neighbours by cosine distance (the `<=>` operator).
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True)  # f"{pdf_id}:{page:04d}:{ordinal:04d}"
    pdf_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pdfs.id", ondelete="CASCADE"), index=True)
    page: Mapped[int]
    ordinal: Mapped[int]
    content: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(CHUNK_EMBEDDING_DIMENSIONS))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
