import uuid
from typing import Literal

from pydantic import BaseModel, Field


class ScoreRequest(BaseModel):
    value: Literal[1, -1] = Field(description="Thumbs up (1) or down (-1).")
    comment: str | None = Field(default=None, max_length=500)


class ScoreResponse(BaseModel):
    message_id: uuid.UUID
    value: Literal[1, -1]
    comment: str | None
