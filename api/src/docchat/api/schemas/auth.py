import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from docchat.db.models import IdentityProvider


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class SigninRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SignoutRequest(BaseModel):
    # "all" revokes every refresh token the user holds: sign out on every device.
    scope: Literal["session", "all"] = "session"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    # From the identity provider the user last signed in with; null for a password account.
    name: str | None
    avatar_url: str | None
    created_at: datetime


class SignInMethods(BaseModel):
    password: bool = Field(description="Whether sign-up and sign-in with a password are on.")
    oauth: list[IdentityProvider] = Field(description="The identity providers on offer.")


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int = Field(description="Seconds until the access token expires.")


class AuthResponse(AccessTokenResponse):
    user: UserOut
