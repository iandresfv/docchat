import uuid

from fastapi import APIRouter, status

from docchat.api.deps import ConversationServiceDep, CurrentUserId
from docchat.api.schemas.common import problems
from docchat.api.schemas.conversations import (
    ConversationDetailOut,
    ConversationList,
    ConversationOut,
    CreateConversation,
    RenameConversation,
)

router = APIRouter(tags=["conversations"])


@router.get("/pdfs/{pdf_id}/conversations", responses=problems(404))
async def list_conversations(
    pdf_id: uuid.UUID, user_id: CurrentUserId, conversations: ConversationServiceDep
) -> ConversationList:
    """Newest first."""
    items = await conversations.for_pdf(user_id, pdf_id)
    return ConversationList(items=[ConversationOut.of(stats) for stats in items])


@router.post(
    "/pdfs/{pdf_id}/conversations",
    status_code=status.HTTP_201_CREATED,
    responses=problems(404, 409, 422),
)
async def create_conversation(
    pdf_id: uuid.UUID,
    user_id: CurrentUserId,
    conversations: ConversationServiceDep,
    body: CreateConversation | None = None,
) -> ConversationOut:
    """409 `pdf-not-ready` until the PDF's ingestion has finished."""
    body = body or CreateConversation()
    requested = body.components
    stats = await conversations.create(
        user_id,
        pdf_id,
        title=body.title,
        components={
            "llm": requested.llm,
            "retriever": requested.retriever,
            "memory": requested.memory,
        },
    )
    return ConversationOut.of(stats)


@router.get("/conversations/{conversation_id}", responses=problems(404))
async def get_conversation(
    conversation_id: uuid.UUID, user_id: CurrentUserId, conversations: ConversationServiceDep
) -> ConversationDetailOut:
    return ConversationDetailOut.of_detail(await conversations.get(user_id, conversation_id))


@router.patch("/conversations/{conversation_id}", responses=problems(404, 422))
async def rename_conversation(
    conversation_id: uuid.UUID,
    body: RenameConversation,
    user_id: CurrentUserId,
    conversations: ConversationServiceDep,
) -> ConversationOut:
    return ConversationOut.of(await conversations.rename(user_id, conversation_id, body.title))


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(404),
)
async def delete_conversation(
    conversation_id: uuid.UUID, user_id: CurrentUserId, conversations: ConversationServiceDep
) -> None:
    await conversations.delete(user_id, conversation_id)
