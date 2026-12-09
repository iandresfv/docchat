"""Sign-in through an identity provider: OAuth 2.0 with Google (OpenID Connect) and GitHub.

Authlib runs the protocol. In a signed session cookie it keeps the `state` that ties the callback
to the browser that began the flow, and the PKCE verifier that ties the code exchange to this
server. It exchanges the code and, for Google, checks the ID token's signature, issuer, audience,
expiry and nonce. This module names the providers, builds the callback URL from the configured
public origin and turns what each provider answers into one `ProviderProfile`.

The provider's access token is used to read the profile and then dropped: nothing stored here
can act on anyone's Google or GitHub account.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Literal

import httpx2
import structlog
from authlib.common.errors import AuthlibBaseError
from authlib.integrations.starlette_client import OAuth, OAuthError
from joserfc.errors import JoseError
from starlette.requests import Request
from starlette.responses import Response

from docchat.core.errors import NotFound
from docchat.core.settings import Settings, require_secret
from docchat.db.models import IdentityProvider
from docchat.services.auth_service import ProviderProfile

logger = structlog.get_logger("docchat.auth")

# The session cookie holds the flow's state between the two redirects, and nothing else.
SESSION_COOKIE = "docchat_oauth"
SESSION_PATH = "/api/v1/auth/oauth"
SESSION_TTL_SECONDS = 600

GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"
GITHUB_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
MAX_NAME_LENGTH = 200
MAX_URL_LENGTH = 2000

type Rejection = Literal["cancelled", "email-not-verified", "failed"]


class SignInRejected(Exception):
    """The provider flow did not end in a usable profile. `reason` goes to the sign-in page."""

    def __init__(self, reason: Rejection) -> None:
        super().__init__(reason)
        self.reason: Rejection = reason


class IdentityProviders:
    """The OAuth clients this deployment has credentials for. Building it connects to nothing:
    Google's endpoints are discovered on the first sign-in and kept. `transport` stands in for
    the network in tests."""

    def __init__(
        self, settings: Settings, *, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self._callback_base = (settings.api_public_url or settings.public_base_url).rstrip("/")
        self.enabled = [IdentityProvider(name) for name in settings.identity_providers]
        http: dict[str, Any] = {"code_challenge_method": "S256"}
        if transport is not None:
            http["transport"] = transport
        oauth = OAuth()
        self._clients: dict[IdentityProvider, Any] = {}
        if IdentityProvider.GOOGLE in self.enabled:
            self._clients[IdentityProvider.GOOGLE] = oauth.register(
                IdentityProvider.GOOGLE.value,
                client_id=settings.google_client_id,
                client_secret=require_secret(settings.google_client_secret, "GOOGLE_CLIENT_SECRET"),
                server_metadata_url=GOOGLE_METADATA_URL,
                # Always ask which Google account: a shared browser must not sign in silently.
                authorize_params={"prompt": "select_account"},
                client_kwargs={"scope": "openid email profile", **http},
            )
        if IdentityProvider.GITHUB in self.enabled:
            self._clients[IdentityProvider.GITHUB] = oauth.register(
                IdentityProvider.GITHUB.value,
                client_id=settings.github_client_id,
                client_secret=require_secret(settings.github_client_secret, "GITHUB_CLIENT_SECRET"),
                authorize_url="https://github.com/login/oauth/authorize",
                access_token_url="https://github.com/login/oauth/access_token",
                api_base_url="https://api.github.com/",
                # user:email reads the addresses and whether each is verified; nothing else.
                # GitHub documents the client credentials in the form body.
                client_kwargs={
                    "scope": "user:email",
                    "token_endpoint_auth_method": "client_secret_post",
                    **http,
                },
            )

    async def authorize_redirect(
        self, provider: IdentityProvider, request: Request, *, callback_path: str
    ) -> Response:
        """A redirect to the provider's consent page, with the flow's state saved in the
        session. Raises `SignInRejected` when the provider cannot be reached."""
        client = self._client(provider)
        try:
            response: Response = await client.authorize_redirect(
                request, f"{self._callback_base}{callback_path}"
            )
        except httpx2.HTTPError as exc:
            logger.warning("auth.provider_unreachable", provider=provider.value, error=str(exc))
            raise SignInRejected("failed") from exc
        return response

    async def fetch_profile(self, provider: IdentityProvider, request: Request) -> ProviderProfile:
        """Finish the flow the callback request belongs to and return who signed in.

        Raises `SignInRejected`: the user declined, the `state` is not this browser's, the
        provider refused the code, or it reports no verified email.
        """
        client = self._client(provider)
        try:
            token = await client.authorize_access_token(request)
            if provider is IdentityProvider.GOOGLE:
                return google_profile(token.get("userinfo") or {})
            user = await client.get("user", token=token, headers=GITHUB_HEADERS)
            user.raise_for_status()
            emails = await client.get("user/emails", token=token, headers=GITHUB_HEADERS)
            emails.raise_for_status()
            return github_profile(user.json(), emails.json())
        except OAuthError as exc:
            reason: Rejection = "cancelled" if exc.error == "access_denied" else "failed"
            logger.warning("auth.provider_rejected", provider=provider.value, error=exc.error)
            raise SignInRejected(reason) from exc
        except (AuthlibBaseError, JoseError, httpx2.HTTPError, ValueError) as exc:
            logger.warning("auth.provider_failed", provider=provider.value, error=str(exc))
            raise SignInRejected("failed") from exc

    def _client(self, provider: IdentityProvider) -> Any:
        client = self._clients.get(provider)
        if client is None:
            raise NotFound(f"Sign-in with {provider.value} is not enabled here.")
        return client


def google_profile(claims: Mapping[str, Any]) -> ProviderProfile:
    """From the ID token's claims, which Authlib has already validated."""
    email = claims.get("email")
    if not email or claims.get("email_verified") not in (True, "true"):
        raise SignInRejected("email-not-verified")
    return ProviderProfile(
        provider=IdentityProvider.GOOGLE,
        subject=str(claims["sub"]),
        email=str(email),
        name=_text(claims.get("name")),
        avatar_url=_https_url(claims.get("picture")),
    )


def github_profile(user: Mapping[str, Any], emails: Sequence[Mapping[str, Any]]) -> ProviderProfile:
    """From `GET /user` and `GET /user/emails`. GitHub lets an account hold addresses it never
    confirmed, so only the primary one, and only when verified, counts."""
    email = next(
        (entry.get("email") for entry in emails if entry.get("primary") and entry.get("verified")),
        None,
    )
    if not email:
        raise SignInRejected("email-not-verified")
    return ProviderProfile(
        provider=IdentityProvider.GITHUB,
        subject=str(user["id"]),
        email=str(email),
        name=_text(user.get("name")) or _text(user.get("login")),
        avatar_url=_https_url(user.get("avatar_url")),
    )


def _text(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:MAX_NAME_LENGTH]


def _https_url(value: object) -> str | None:
    # The client puts this in an <img>: nothing but an https URL gets stored.
    if not isinstance(value, str) or not value.startswith("https://"):
        return None
    return value if len(value) <= MAX_URL_LENGTH else None
