"""`/api/v1/auth/oauth`: sign-in through an identity provider.

Both routes are pages the browser navigates to, not calls the client makes: they answer with
redirects, and a failure goes back to the sign-in page with an `error` code for it to explain.
A successful callback sets the same refresh cookie a password sign-in does, so the client finds
its session the way it does after a reload: by calling `/auth/refresh`.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import RedirectResponse, Response

from docchat.api.deps import (
    AuthServiceDep,
    IdentityProvidersDep,
    ResourcesDep,
    SettingsDep,
    limit_auth_attempts,
)
from docchat.api.oauth import SignInRejected
from docchat.api.routes.auth import set_refresh_cookie
from docchat.api.schemas.common import problems
from docchat.core.errors import RateLimited
from docchat.core.settings import Settings
from docchat.db.models import IdentityProvider
from docchat.services.auth_service import EmailNotLinkable

router = APIRouter(prefix="/auth/oauth", tags=["auth"])

# The client's sign-in page, and where a sign-in lands when it asked for nowhere else.
SIGNIN_PAGE = "/signin"
DEFAULT_RETURN_TO = "/"
RETURN_TO_KEY = "return_to"
MAX_RETURN_TO_LENGTH = 512


def safe_return_to(value: object) -> str:
    """A path inside the app, or the default: the redirect after a sign-in must never leave the
    site. `//host` and `/\\host` are other sites to a browser, hence the checks."""
    if (
        not isinstance(value, str)
        or len(value) > MAX_RETURN_TO_LENGTH
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(char) < 32 for char in value)
    ):
        return DEFAULT_RETURN_TO
    return value


def _to_app(settings: Settings, path: str) -> RedirectResponse:
    # Absolute, on the app's own origin: right even when the API has a host of its own, and
    # nothing a request carries can move it elsewhere.
    return RedirectResponse(f"{settings.public_base_url.rstrip('/')}{path}", status_code=303)


def _to_signin(settings: Settings, error: str) -> RedirectResponse:
    return _to_app(settings, f"{SIGNIN_PAGE}?error={error}")


@router.get(
    "/{provider}/start",
    status_code=302,
    response_class=RedirectResponse,
    responses=problems(404, 422),
)
async def start(
    provider: IdentityProvider,
    request: Request,
    providers: IdentityProvidersDep,
    resources: ResourcesDep,
    settings: SettingsDep,
    return_to: Annotated[str, Query(alias="returnTo")] = DEFAULT_RETURN_TO,
) -> Response:
    """Send the browser to the provider's consent page. `returnTo` is the path inside the app
    to land on after signing in."""
    try:
        await limit_auth_attempts(request, resources, settings)
    except RateLimited:
        return _to_signin(settings, "rate-limited")
    request.session[RETURN_TO_KEY] = safe_return_to(return_to)
    callback_path = request.app.url_path_for("oauth_callback", provider=provider.value)
    try:
        return await providers.authorize_redirect(
            provider, request, callback_path=str(callback_path)
        )
    except SignInRejected as exc:
        request.session.clear()
        return _to_signin(settings, exc.reason)


@router.get(
    "/{provider}/callback",
    name="oauth_callback",
    status_code=303,
    response_class=RedirectResponse,
    responses=problems(404, 422),
)
async def callback(
    provider: IdentityProvider,
    request: Request,
    providers: IdentityProvidersDep,
    auth: AuthServiceDep,
    settings: SettingsDep,
) -> Response:
    """Where the provider sends the browser back. Signs the user in, creating the account on a
    first visit, sets the refresh cookie and redirects into the app."""
    return_to = safe_return_to(request.session.get(RETURN_TO_KEY))
    try:
        profile = await providers.fetch_profile(provider, request)
        signed_in = await auth.signin_with_provider(profile)
    except SignInRejected as exc:
        return _to_signin(settings, exc.reason)
    except EmailNotLinkable:
        return _to_signin(settings, "email-in-use")
    finally:
        request.session.clear()  # one flow, one use: the cookie goes with it
    response = _to_app(settings, return_to)
    set_refresh_cookie(response, signed_in.tokens, settings)
    return response
