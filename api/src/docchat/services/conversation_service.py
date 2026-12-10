"""Conversations about a PDF: create (with the experiment arms fixed), list, show, rename,
delete. Every method acts on the caller's own conversations only."""

import random
import uuid
from dataclasses import dataclass

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.core.errors import ErrorCode, InvalidField, NotFound, PdfNotReady
from docchat.core.settings import Settings
from docchat.db.models import Conversation, PdfStatus
from docchat.db.repositories.conversations import ConversationRepository, ConversationStats
from docchat.db.repositories.experiments import ExperimentRepository
from docchat.db.repositories.messages import MessageRepository, MessageWithScore
from docchat.db.repositories.pdfs import PdfRepository
from docchat.rag.components.catalog import AXES, Axis
from docchat.rag.selection import select_arms

logger = structlog.get_logger("docchat.conversations")


@dataclass(frozen=True, slots=True)
class ConversationDetail:
    stats: ConversationStats
    messages: list[MessageWithScore]


class ConversationService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        conversations: ConversationRepository,
        messages: MessageRepository,
        pdfs: PdfRepository,
        experiments: ExperimentRepository,
        settings: Settings,
        rng: random.Random,
    ) -> None:
        self._session = session
        self._conversations = conversations
        self._messages = messages
        self._pdfs = pdfs
        self._experiments = experiments
        self._settings = settings
        self._rng = rng

    async def create(
        self,
        user_id: uuid.UUID,
        pdf_id: uuid.UUID,
        *,
        title: str | None,
        components: dict[Axis, str | None],
    ) -> ConversationStats:
        pdf = await self._pdfs.get_owned(user_id, pdf_id)
        if pdf is None:
            raise NotFound(f"PDF {pdf_id} does not exist.")
        if pdf.status != PdfStatus.READY:
            raise PdfNotReady(
                f"PDF {pdf_id} is {pdf.status}: wait until it is ready.",
                code=ErrorCode.PDF_NOT_READY,
                params={"status": pdf.status},
            )
        chosen = await self._arms(components)
        if title is None:
            title = f"Conversation {await self._conversations.count_for_pdf(pdf_id) + 1}"
        conversation = await self._conversations.add(
            Conversation(
                pdf_id=pdf_id,
                user_id=user_id,
                title=title,
                llm=chosen["llm"],
                retriever=chosen["retriever"],
                memory=chosen["memory"],
                # Arms the user chose stay out of the experiment summary by default.
                pinned=any(components.values()),
            )
        )
        await self._session.commit()
        logger.info("conversation.created", conversation_id=str(conversation.id), **chosen)
        return ConversationStats(conversation, message_count=0, last_message_at=None)

    async def for_pdf(self, user_id: uuid.UUID, pdf_id: uuid.UUID) -> list[ConversationStats]:
        if await self._pdfs.get_owned(user_id, pdf_id) is None:
            raise NotFound(f"PDF {pdf_id} does not exist.")
        return await self._conversations.for_pdf(user_id, pdf_id)

    async def get(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> ConversationDetail:
        stats = await self._owned(user_id, conversation_id)
        messages = await self._messages.in_conversation(conversation_id, viewer_id=user_id)
        return ConversationDetail(stats, messages)

    async def rename(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, title: str
    ) -> ConversationStats:
        stats = await self._owned(user_id, conversation_id)
        stats.conversation.title = title
        await self._session.commit()
        return stats

    async def delete(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> None:
        stats = await self._owned(user_id, conversation_id)
        await self._conversations.delete(stats.conversation)
        await self._session.commit()

    async def _owned(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> ConversationStats:
        stats = await self._conversations.get_owned(user_id, conversation_id)
        if stats is None:
            raise NotFound(f"Conversation {conversation_id} does not exist.")
        return stats

    async def _arms(self, requested: dict[Axis, str | None]) -> dict[Axis, str]:
        """The requested arm per axis, checked against the enabled ones; the selection policy
        (or, with it disabled, the defaults) fills the rest."""
        enabled: dict[Axis, list[str]] = {
            axis: getattr(self._settings, f"{axis}_arms") for axis in AXES
        }
        for axis in AXES:
            arm = requested.get(axis)
            if arm is not None and arm not in enabled[axis]:
                raise InvalidField(
                    ["body", "components", axis],
                    f"unknown or disabled {axis} arm {arm!r}; enabled: {', '.join(enabled[axis])}",
                )
        if self._settings.selection_enabled:
            picked = select_arms(
                enabled,
                await self._experiments.arm_stats(),
                epsilon=self._settings.selection_epsilon,
                min_samples=self._settings.selection_min_samples,
                rng=self._rng,
            )
        else:
            picked = {
                "llm": self._settings.default_llm,
                "retriever": enabled["retriever"][0],
                "memory": enabled["memory"][0],
            }
        return {axis: requested.get(axis) or picked[axis] for axis in AXES}
