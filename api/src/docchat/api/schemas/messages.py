from typing import Annotated

from pydantic import BaseModel, StringConstraints

from docchat.api.schemas.conversations import MessageOut

Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class SendMessage(BaseModel):
    content: Content


class SendMessageResponse(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut


class UsagePeriod(BaseModel):
    tokens: int
    cost_usd: float
    messages: int


class UsageLimits(BaseModel):
    daily_tokens: int


class UsageMe(BaseModel):
    today: UsagePeriod
    month: UsagePeriod
    limits: UsageLimits
