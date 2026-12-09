"""Sign-in through Google and GitHub, with Authlib talking to both providers' endpoints answered
in-process: the real `state`, PKCE, code exchange and ID token checks, minus the network.

Authlib calls the providers with httpx2; the tests call the API with httpx, like every other."""

import time
from base64 import b64encode
from typing import Any
from urllib.parse import parse_qs

import httpx
import httpx2
import pytest
from fastapi import FastAPI
from joserfc import jwt
from joserfc.jwk import RSAKey
from pydantic import SecretStr

from docchat.api.oauth import GOOGLE_METADATA_URL, IdentityProviders
from docchat.core.settings import Settings

from .conftest import PASSWORD

AUTH = "/api/v1/auth"
PUBLIC_URL = "https://docchat.test"
GOOGLE_ISSUER = "https://accounts.google.com"
GOOGLE_PICTURE = "https://lh3.googleusercontent.com/a/ana"
GITHUB_AVATAR = "https://avatars.githubusercontent.com/u/583231"


class ProviderSites:
    """Google's and GitHub's HTTP endpoints. Tests change what they answer through the
    attributes, and read back what the API sent them."""

    def __init__(self) -> None:
        self.key = RSAKey.generate_key(2048, parameters={"kid": "test-key"})
        self.google_claims: dict[str, Any] = {
            "iss": GOOGLE_ISSUER,
            "aud": "google-id",
            "sub": "1098",
            "email": "ana@example.com",
            "email_verified": True,
            "name": "Ana Soto",
            "picture": GOOGLE_PICTURE,
        }
        self.github_user: dict[str, Any] = {
            "id": 583231,
            "login": "anasoto",
            "name": "Ana S.",
            "avatar_url": GITHUB_AVATAR,
        }
        self.github_emails: list[dict[str, Any]] = [
            {"email": "ana@example.com", "primary": True, "verified": True}
        ]
        self.nonce: str | None = None  # the one the browser carried to Google
        self.token_requests: list[dict[str, list[str]]] = []
        self.token_authorizations: list[str | None] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        if url == GOOGLE_METADATA_URL:
            return httpx2.Response(
                200,
                json={
                    "issuer": GOOGLE_ISSUER,
                    "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                    "token_endpoint": "https://oauth2.googleapis.com/token",
                    "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
                    "id_token_signing_alg_values_supported": ["RS256"],
                },
            )
        if url == "https://www.googleapis.com/oauth2/v3/certs":
            return httpx2.Response(200, json={"keys": [self.key.as_dict(private=False)]})
        if url == "https://oauth2.googleapis.com/token":
            self.token_requests.append(parse_qs(request.content.decode()))
            self.token_authorizations.append(request.headers.get("authorization"))
            return httpx2.Response(200, json=self._token() | {"id_token": self._id_token()})
        if url == "https://github.com/login/oauth/access_token":
            self.token_requests.append(parse_qs(request.content.decode()))
            return httpx2.Response(200, json=self._token())
        if url == "https://api.github.com/user":
            return httpx2.Response(200, json=self.github_user)
        if url == "https://api.github.com/user/emails":
            return httpx2.Response(200, json=self.github_emails)
        return httpx2.Response(404)

    def _token(self) -> dict[str, Any]:
        return {"access_token": "provider-access-token", "token_type": "Bearer"}

    def _id_token(self) -> str:
        now = int(time.time())
        claims = self.google_claims | {"iat": now, "exp": now + 300, "nonce": self.nonce}
        return jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, self.key)


@pytest.fixture
def settings(worker_settings: Settings) -> Settings:
    return worker_settings.model_copy(
        update={
            "public_base_url": PUBLIC_URL,
            "google_client_id": "google-id",
            "google_client_secret": SecretStr("google-secret"),
            "github_client_id": "github-id",
            "github_client_secret": SecretStr("github-secret"),
        }
    )


@pytest.fixture
def sites(app: FastAPI, settings: Settings) -> ProviderSites:
    sites = ProviderSites()
    app.state.identity_providers = IdentityProviders(
        settings, transport=httpx2.MockTransport(sites)
    )
    return sites


async def begin(client: httpx.AsyncClient, provider: str, **params: str) -> httpx.URL:
    """Start a sign-in and return where the browser is sent: the provider's consent page."""
    response = await client.get(f"{AUTH}/oauth/{provider}/start", params=params)
    assert response.status_code == 302, response.text
    return httpx.URL(response.headers["location"])


async def sign_in(
    client: httpx.AsyncClient, sites: ProviderSites, provider: str, **params: str
) -> httpx.Response:
    """The whole flow, as a browser that approves at the provider would run it."""
    consent = await begin(client, provider, **params)
    sites.nonce = consent.params.get("nonce")
    return await client.get(
        f"{AUTH}/oauth/{provider}/callback",
        params={"code": "one-time-code", "state": consent.params["state"]},
    )


async def me(client: httpx.AsyncClient) -> dict[str, Any]:
    """The signed-in user, found the way the client finds it: refresh, then /auth/me."""
    refreshed = await client.post(f"{AUTH}/refresh")
    assert refreshed.status_code == 200, refreshed.text
    headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    user: dict[str, Any] = (await client.get(f"{AUTH}/me", headers=headers)).json()
    return user


async def test_the_sign_in_methods_on_offer_are_listed(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    response = await client.get(f"{AUTH}/providers")

    assert response.json() == {"password": True, "oauth": ["google", "github"]}


async def test_start_sends_the_browser_to_the_provider_with_state_pkce_and_our_callback(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    response = await client.get(f"{AUTH}/oauth/github/start")

    consent = httpx.URL(response.headers["location"])
    assert consent.host == "github.com" and consent.path == "/login/oauth/authorize"
    # Built from PUBLIC_BASE_URL, whatever Host the request carried.
    assert consent.params["redirect_uri"] == f"{PUBLIC_URL}{AUTH}/oauth/github/callback"
    assert consent.params["client_id"] == "github-id"
    assert consent.params["scope"] == "user:email"
    assert consent.params["state"]
    assert consent.params["code_challenge_method"] == "S256" and consent.params["code_challenge"]
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("docchat_oauth=")
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "path=/api/v1/auth/oauth" in cookie and "max-age=600" in cookie


async def test_a_google_sign_in_creates_the_account_and_starts_a_session(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    response = await sign_in(client, sites, "google", returnTo="/documents")

    assert response.status_code == 303
    assert response.headers["location"] == f"{PUBLIC_URL}/documents"
    cookies = response.headers.get_list("set-cookie")
    refresh = next(c for c in cookies if c.startswith("docchat_refresh="))
    assert "HttpOnly" in refresh and "Path=/api/v1/auth" in refresh
    # The flow's cookie is spent.
    assert any(c.startswith("docchat_oauth=null") or 'docchat_oauth=""' in c for c in cookies)
    user = await me(client)
    assert user["email"] == "ana@example.com"
    assert (user["name"], user["avatar_url"]) == ("Ana Soto", GOOGLE_PICTURE)
    # The code was exchanged with the PKCE verifier, as the client the secret proves we are.
    exchange = sites.token_requests[0]
    assert exchange["code"] == ["one-time-code"] and exchange["code_verifier"][0]
    assert exchange["redirect_uri"] == [f"{PUBLIC_URL}{AUTH}/oauth/google/callback"]
    credentials = b64encode(b"google-id:google-secret").decode()
    assert sites.token_authorizations == [f"Basic {credentials}"]


async def test_a_github_sign_in_reads_the_profile_and_the_verified_email(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    response = await sign_in(client, sites, "github")

    assert response.status_code == 303 and response.headers["location"] == f"{PUBLIC_URL}/"
    user = await me(client)
    assert user["email"] == "ana@example.com"
    assert (user["name"], user["avatar_url"]) == ("Ana S.", GITHUB_AVATAR)
    exchange = sites.token_requests[0]
    assert exchange["client_secret"] == ["github-secret"] and exchange["code_verifier"][0]


async def test_signing_in_again_finds_the_same_account_even_after_the_email_changed(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    await sign_in(client, sites, "google")
    first = await me(client)
    sites.google_claims["email"] = "ana.new@example.com"
    sites.google_claims["name"] = "Ana Soto Rojas"

    await sign_in(client, sites, "google")

    second = await me(client)
    assert second["id"] == first["id"]
    assert second["email"] == "ana@example.com"  # the account keeps the address it was made with
    assert second["name"] == "Ana Soto Rojas"


async def test_a_second_provider_with_the_same_verified_email_joins_the_account(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    await sign_in(client, sites, "google")
    with_google = await me(client)

    await sign_in(client, sites, "github")

    with_github = await me(client)
    assert with_github["id"] == with_google["id"]


async def test_an_account_whose_email_nobody_proved_is_never_joined(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    # Someone signs up with a password and Ana's address before she ever visits.
    squatter = await client.post(
        f"{AUTH}/signup", json={"email": "ana@example.com", "password": PASSWORD}
    )
    client.cookies.clear()

    response = await sign_in(client, sites, "google")

    assert response.headers["location"] == f"{PUBLIC_URL}/signin?error=email-in-use"
    assert not any(
        c.startswith("docchat_refresh=") for c in response.headers.get_list("set-cookie")
    )
    headers = {"Authorization": f"Bearer {squatter.json()['access_token']}"}
    assert (await client.get(f"{AUTH}/me", headers=headers)).json()["name"] is None


async def test_a_provider_account_without_a_verified_email_is_refused(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    sites.github_emails = [{"email": "ana@example.com", "primary": True, "verified": False}]

    response = await sign_in(client, sites, "github")

    assert response.headers["location"] == f"{PUBLIC_URL}/signin?error=email-not-verified"
    assert (await client.post(f"{AUTH}/refresh")).status_code == 401


async def test_a_callback_this_browser_did_not_start_is_refused(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    consent = await begin(client, "github")
    client.cookies.clear()  # another browser: it has the URL but not the flow's cookie

    response = await client.get(
        f"{AUTH}/oauth/github/callback",
        params={"code": "one-time-code", "state": consent.params["state"]},
    )

    assert response.headers["location"] == f"{PUBLIC_URL}/signin?error=failed"
    assert sites.token_requests == []  # refused before the code was ever exchanged


async def test_a_callback_cannot_be_replayed(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    consent = await begin(client, "github")
    callback = {"code": "one-time-code", "state": consent.params["state"]}
    await client.get(f"{AUTH}/oauth/github/callback", params=callback)

    replay = await client.get(f"{AUTH}/oauth/github/callback", params=callback)

    assert replay.headers["location"] == f"{PUBLIC_URL}/signin?error=failed"
    assert len(sites.token_requests) == 1


@pytest.mark.parametrize(
    "tampered",
    [{"aud": "another-app"}, {"iss": "https://accounts.evil.example"}],
)
async def test_an_id_token_meant_for_someone_else_is_refused(
    client: httpx.AsyncClient, sites: ProviderSites, tampered: dict[str, str]
) -> None:
    sites.google_claims |= tampered

    response = await sign_in(client, sites, "google")

    assert response.headers["location"] == f"{PUBLIC_URL}/signin?error=failed"


async def test_an_id_token_from_another_sign_in_is_refused(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    consent = await begin(client, "google")
    sites.nonce = "the-nonce-of-some-other-flow"

    response = await client.get(
        f"{AUTH}/oauth/google/callback",
        params={"code": "one-time-code", "state": consent.params["state"]},
    )

    assert response.headers["location"] == f"{PUBLIC_URL}/signin?error=failed"


async def test_declining_at_the_provider_goes_back_to_the_sign_in_page(
    client: httpx.AsyncClient, sites: ProviderSites
) -> None:
    consent = await begin(client, "github")

    response = await client.get(
        f"{AUTH}/oauth/github/callback",
        params={"error": "access_denied", "state": consent.params["state"]},
    )

    assert response.headers["location"] == f"{PUBLIC_URL}/signin?error=cancelled"


@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example", "/\\evil.example"])
async def test_the_redirect_after_signing_in_never_leaves_the_app(
    client: httpx.AsyncClient, sites: ProviderSites, target: str
) -> None:
    response = await sign_in(client, sites, "github", returnTo=target)

    assert response.headers["location"] == f"{PUBLIC_URL}/"


async def test_starting_a_sign_in_is_rate_limited_per_client(
    client: httpx.AsyncClient, sites: ProviderSites, settings: Settings
) -> None:
    for _ in range(settings.rate_limit_auth_per_min):
        await begin(client, "github")

    response = await client.get(f"{AUTH}/oauth/github/start")

    assert response.status_code == 303
    assert response.headers["location"] == f"{PUBLIC_URL}/signin?error=rate-limited"


async def test_an_api_on_its_own_host_gets_the_callback_and_the_app_gets_the_user(
    client: httpx.AsyncClient, sites: ProviderSites, settings: Settings
) -> None:
    api_url = "https://api.docchat.test"
    client_app: FastAPI = client._transport.app  # type: ignore[attr-defined]
    client_app.state.identity_providers = IdentityProviders(
        settings.model_copy(update={"api_public_url": api_url}),
        transport=httpx2.MockTransport(sites),
    )

    consent = await begin(client, "github")
    response = await client.get(
        f"{AUTH}/oauth/github/callback",
        params={"code": "one-time-code", "state": consent.params["state"]},
    )

    assert consent.params["redirect_uri"] == f"{api_url}{AUTH}/oauth/github/callback"
    assert response.headers["location"] == f"{PUBLIC_URL}/"


async def test_a_provider_without_credentials_is_not_found(
    client: httpx.AsyncClient, settings: Settings
) -> None:
    # No `sites` fixture, and the Google client removed: only GitHub is configured.
    client_app: FastAPI = client._transport.app  # type: ignore[attr-defined]
    client_app.state.identity_providers = IdentityProviders(
        settings.model_copy(update={"google_client_id": None})
    )

    response = await client.get(f"{AUTH}/oauth/google/start")

    assert response.status_code == 404
    assert (await client.get(f"{AUTH}/providers")).json()["oauth"] == ["github"]


async def test_password_routes_are_gone_when_password_sign_in_is_off(
    client: httpx.AsyncClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The routes read the live settings on every request.
    monkeypatch.setattr(settings, "auth_password_enabled", False)
    credentials = {"email": "ana@example.com", "password": PASSWORD}

    signup = await client.post(f"{AUTH}/signup", json=credentials)
    signin = await client.post(f"{AUTH}/signin", json=credentials)

    assert (signup.status_code, signin.status_code) == (404, 404)
    assert (await client.get(f"{AUTH}/providers")).json()["password"] is False
