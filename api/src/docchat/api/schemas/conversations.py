import uuid
from datetime import datetime
from typing import Annotated, Any, Self

from pydantic import BaseModel, Field, StringConstraints

from docchat.db.models import MessageRole
from docchat.db.repositories.conversations import ConversationStats
from docchat.db.repositories.messages import MessageWithScore
from docchat.services.conversation_service import ConversationDetail

# Surrounding spaces are dropped before the length check: "   " is empty, not three characters.
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ComponentsIn(BaseModel):
    llm: str | None = None
    retriever: str | None = None
    memory: str | None = None


class CreateConversation(BaseModel):
    title: Title | None = None
    components: ComponentsIn = Field(
        default_factory=ComponentsIn,
        description="Arms to pin; the selection policy, or the defaults, fill the omitted axes.",
    )


class RenameConversation(BaseModel):
    title: Title


class Components(BaseModel):
    llm: str
    retriever: str
    memory: str


class ConversationOut(BaseModel):
    id: uuid.UUID
    pdf_id: uuid.UUID
    title: str
    components: Components
    pinned: bool
    message_count: int
    last_message_at: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, stats: ConversationStats) -> Self:
        c = stats.conversation
        return cls(
            id=c.id,
            pdf_id=c.pdf_id,
            title=c.title,
            components=Components(llm=c.llm, retriever=c.retriever, memory=c.memory),
            pinned=c.pinned,
            message_count=stats.message_count,
            last_message_at=stats.last_message_at,
            created_at=c.created_at,
        )


class ConversationList(BaseModel):
    items: list[ConversationOut]


class ScoreOut(BaseModel):
    value: int
    comment: str | None


class MessageOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    seq: int
    role: MessageRole
    content: str
    sources: list[dict[str, Any]] | None = None
    usage: dict[str, Any] | None = None
    latency_ms: int | None = None
    finish_reason: str | None = None
    created_at: datetime
    score: ScoreOut | None = None

    @classmethod
    def of(cls, item: MessageWithScore) -> Self:
        m, s = item.message, item.score
        return cls(
            id=m.id,
            conversation_id=m.conversation_id,
            seq=m.seq,
            role=m.role,
            content=m.content,
            sources=m.sources,
            usage=m.usage,
            latency_ms=m.latency_ms,
            finish_reason=m.finish_reason,
            created_at=m.created_at,
            score=ScoreOut(value=s.value, comment=s.comment) if s else None,
        )


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut]

    @classmethod
    def of_detail(cls, detail: ConversationDetail) -> Self:
        return cls(
            **ConversationOut.of(detail.stats).model_dump(),
            messages=[MessageOut.of(item) for item in detail.messages],
        )
