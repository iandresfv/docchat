import uuid

from fastapi import APIRouter, status

from docchat.api.deps import CurrentUserId, ScoringServiceDep
from docchat.api.schemas.common import problems
from docchat.api.schemas.scores import ScoreRequest, ScoreResponse

router = APIRouter(prefix="/messages/{message_id}/score", tags=["scores"])


@router.put("", responses=problems(404, 422))
async def put_score(
    message_id: uuid.UUID, body: ScoreRequest, user_id: CurrentUserId, scoring: ScoringServiceDep
) -> ScoreResponse:
    """Rate an answer; rating it again replaces the previous score. 422 for a question."""
    result = await scoring.put(user_id, message_id, value=body.value, comment=body.comment)
    return ScoreResponse(message_id=result.message_id, value=body.value, comment=result.comment)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, responses=problems(404))
async def delete_score(
    message_id: uuid.UUID, user_id: CurrentUserId, scoring: ScoringServiceDep
) -> None:
    await scoring.delete(user_id, message_id)
