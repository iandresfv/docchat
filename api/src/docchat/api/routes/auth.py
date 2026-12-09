"""`/api/v1/auth`: the access token travels in the body, the refresh token in an HttpOnly
cookie the browser sends only to these paths. Sign-in through an identity provider is in
`routes/oauth.py`."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from docchat.api.deps import (
    AccountServiceDep,
    AuthServiceDep,
    CurrentUserId,
    IdentityProvidersDep,
    OptionalUserId,
    SettingsDep,
    limit_auth_attempts,
    require_password_auth,
)
from docchat.api.schemas.auth import (
    AccessTokenResponse,
    AuthResponse,
    SignInMethods,
    SigninRequest,
    SignoutRequest,
    SignupRequest,
    UserOut,
)
from docchat.api.schemas.common import problems
from docchat.core.settings import Settings
from docchat.services.auth_service import IssuedTokens, SignedIn

REFRESH_COOKIE = "docchat_refresh"
COOKIE_PATH = "/api/v1/auth"

router = APIRouter(prefix="/auth", tags=["auth"])
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def set_refresh_cookie(response: Response, tokens: IssuedTokens, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token,
        max_age=settings.jwt_refresh_ttl_seconds,
        path=COOKIE_PATH,
        httponly=True,  # JavaScript cannot read it, so an XSS cannot steal it
        secure=settings.cookie_secure,
        samesite="lax",  # not sent on cross-site POSTs: no CSRF on refresh
    )


def _auth_response(signed_in: SignedIn) -> AuthResponse:
    return AuthResponse(
        user=UserOut.model_validate(signed_in.user),
        access_token=signed_in.tokens.access.token,
        expires_in=signed_in.tokens.access.expires_in,
    )


@router.get("/providers")
async def sign_in_methods(settings: SettingsDep, providers: IdentityProvidersDep) -> SignInMethods:
    """How this deployment lets people sign in. A provider signs in at
    `/auth/oauth/{provider}/start`, which the browser navigates to."""
    return SignInMethods(password=settings.auth_password_enabled, oauth=providers.enabled)


@router.post(
    "/signup",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_password_auth), Depends(limit_auth_attempts)],
    responses=problems(404, 409, 422, 429),
)
async def signup(
    body: SignupRequest, response: Response, auth: AuthServiceDep, settings: SettingsDep
) -> AuthResponse:
    signed_in = await auth.signup(body.email, body.password)
    set_refresh_cookie(response, signed_in.tokens, settings)
    return _auth_response(signed_in)


@router.post(
    "/signin",
    dependencies=[Depends(require_password_auth), Depends(limit_auth_attempts)],
    responses=problems(401, 404, 422, 429),
)
async def signin(
    body: SigninRequest, response: Response, auth: AuthServiceDep, settings: SettingsDep
) -> AuthResponse:
    signed_in = await auth.signin(body.email, body.password)
    set_refresh_cookie(response, signed_in.tokens, settings)
    return _auth_response(signed_in)


@router.post("/refresh", responses=problems(401))
async def refresh(
    response: Response, auth: AuthServiceDep, settings: SettingsDep, token: RefreshCookie = None
) -> AccessTokenResponse:
    """Rotate the refresh cookie and return a new access token. A refresh token works once;
    presenting a used one revokes every token from that sign-in."""
    tokens = await auth.refresh(token)
    set_refresh_cookie(response, tokens, settings)
    return AccessTokenResponse(
        access_token=tokens.access.token, expires_in=tokens.access.expires_in
    )


@router.post("/signout", status_code=status.HTTP_204_NO_CONTENT)
async def signout(
    response: Response,
    auth: AuthServiceDep,
    user_id: OptionalUserId,
    token: RefreshCookie = None,
    body: SignoutRequest | None = None,
) -> None:
    everywhere = body is not None and body.scope == "all"
    await auth.signout(token, user_id=user_id, everywhere=everywhere)
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)


@router.get("/me", responses=problems(401))
async def me(user_id: CurrentUserId, auth: AuthServiceDep) -> UserOut:
    return UserOut.model_validate(await auth.me(user_id))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, responses=problems(401))
async def delete_me(
    response: Response, user_id: CurrentUserId, accounts: AccountServiceDep
) -> None:
    """Delete the account and everything in it: PDFs, their files and vectors, conversations,
    scores and sessions. It cannot be undone. What its answers cost stays counted, without the
    account, towards the deployment's monthly cap."""
    await accounts.delete(user_id)
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)
