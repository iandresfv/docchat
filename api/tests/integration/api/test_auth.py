import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import pytest
from sqlalchemy import update

from docchat.core.settings import Settings
from docchat.db.models import RefreshToken
from docchat.db.session import Database

from .conftest import PASSWORD, SignUp

AUTH = "/api/v1/auth"


def problem(response: httpx.Response, status: int, slug: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = response.json()
    assert body["type"] == f"https://github.com/iandresfv/docchat/errors/{slug}"
    return body


def use_cookie(client: httpx.AsyncClient, token: str) -> None:
    """Send exactly this refresh token, as a browser holding it would."""
    client.cookies.clear()
    client.cookies.set("docchat_refresh", token)


async def refresh_with(client: httpx.AsyncClient, token: str) -> httpx.Response:
    use_cookie(client, token)
    return await client.post(f"{AUTH}/refresh")


async def test_signup_returns_the_user_an_access_token_and_the_refresh_cookie(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        f"{AUTH}/signup", json={"email": "Ana@Example.com", "password": PASSWORD}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "Ana@example.com"  # the domain is normalized
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 900
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("docchat_refresh=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/api/v1/auth" in cookie
    assert re.search(r"Max-Age=604800", cookie)


async def test_signup_twice_with_the_same_email_in_any_case_is_a_conflict(
    client: httpx.AsyncClient, sign_up: SignUp
) -> None:
    await sign_up("ana@example.com")

    response = await client.post(
        f"{AUTH}/signup", json={"email": "ANA@example.com", "password": PASSWORD}
    )

    assert problem(response, 409, "conflict")["code"] == "email-taken"


async def test_signup_validates_the_email_and_the_password_length(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(f"{AUTH}/signup", json={"email": "nope", "password": "short"})

    body = problem(response, 422, "validation-error")
    assert {tuple(e["loc"]) for e in body["errors"]} == {
        ("body", "email"),
        ("body", "password"),
    }


async def test_signin_accepts_the_password_and_rejects_anything_else_alike(
    client: httpx.AsyncClient, sign_up: SignUp
) -> None:
    await sign_up("ana@example.com")

    ok = await client.post(
        f"{AUTH}/signin", json={"email": "ana@example.com", "password": PASSWORD}
    )
    wrong = await client.post(
        f"{AUTH}/signin", json={"email": "ana@example.com", "password": "wrong password"}
    )
    unknown = await client.post(
        f"{AUTH}/signin", json={"email": "bob@example.com", "password": PASSWORD}
    )

    assert ok.status_code == 200 and ok.json()["user"]["email"] == "ana@example.com"
    assert problem(wrong, 401, "unauthorized")["detail"] == "Invalid email or password."
    assert problem(unknown, 401, "unauthorized")["detail"] == "Invalid email or password."
    assert wrong.json()["code"] == unknown.json()["code"] == "invalid-credentials"
    assert wrong.headers["www-authenticate"] == "Bearer"


async def test_signin_is_rate_limited_per_client_ip(
    client: httpx.AsyncClient, settings: Settings
) -> None:
    attempt = {"email": "ana@example.com", "password": "wrong password"}
    for _ in range(settings.rate_limit_auth_per_min):
        assert (await client.post(f"{AUTH}/signin", json=attempt)).status_code == 401

    response = await client.post(f"{AUTH}/signin", json=attempt)

    problem(response, 429, "rate-limited")
    assert 1 <= int(response.headers["retry-after"]) <= 60


async def test_behind_a_trusted_proxy_each_client_has_its_own_sign_in_attempts(
    client: httpx.AsyncClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The test client connects from 127.0.0.1, standing in for the proxy in front of the API.
    monkeypatch.setattr(settings, "trusted_proxies", ["127.0.0.1"])
    attempt = {"email": "ana@example.com", "password": "wrong password"}

    async def signin(forwarded_for: str) -> httpx.Response:
        headers = {"X-Forwarded-For": forwarded_for}
        return await client.post(f"{AUTH}/signin", json=attempt, headers=headers)

    for _ in range(settings.rate_limit_auth_per_min):
        assert (await signin("203.0.113.7")).status_code == 401

    # One visitor used up their attempts; another is not locked out with them.
    assert (await signin("203.0.113.7")).status_code == 429
    assert (await signin("198.51.100.9")).status_code == 401
    # An address the client wrote in front of the proxy's own entry buys no new attempts.
    assert (await signin("192.0.2.200, 203.0.113.7")).status_code == 429


async def test_me_needs_a_valid_access_token(
    client: httpx.AsyncClient, sign_up: SignUp, settings: Settings
) -> None:
    account = await sign_up("ana@example.com")
    past = datetime.now(UTC) - timedelta(hours=1)
    expired = jwt.encode(
        {"sub": "00000000-0000-4000-8000-000000000001", "iat": past, "exp": past},
        settings.jwt_secret.get_secret_value(),
    )

    me = await client.get(f"{AUTH}/me", headers=account.headers)
    missing = await client.get(f"{AUTH}/me")
    stale = await client.get(f"{AUTH}/me", headers={"Authorization": f"Bearer {expired}"})
    garbage = await client.get(f"{AUTH}/me", headers={"Authorization": "Bearer not.a.jwt"})

    assert me.status_code == 200 and me.json()["email"] == "ana@example.com"
    assert "missing" in str(problem(missing, 401, "unauthorized")["detail"])
    assert "expired" in str(problem(stale, 401, "unauthorized")["detail"])
    assert "invalid" in str(problem(garbage, 401, "unauthorized")["detail"])


async def test_refresh_rotates_the_cookie_and_returns_a_working_access_token(
    client: httpx.AsyncClient, sign_up: SignUp
) -> None:
    account = await sign_up("ana@example.com")

    response = await refresh_with(client, account.refresh_token)

    assert response.status_code == 200
    rotated = response.cookies["docchat_refresh"]
    assert rotated != account.refresh_token
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert (await client.get(f"{AUTH}/me", headers=headers)).status_code == 200


async def test_reusing_a_refresh_token_revokes_the_whole_family(
    client: httpx.AsyncClient, sign_up: SignUp
) -> None:
    account = await sign_up("ana@example.com")
    rotated = (await refresh_with(client, account.refresh_token)).cookies["docchat_refresh"]

    # Someone replays the first token, which was already used once.
    reused = await refresh_with(client, account.refresh_token)
    # The legitimate holder's newer token died with its family.
    after = await refresh_with(client, rotated)

    assert "already used" in str(problem(reused, 401, "unauthorized")["detail"])
    problem(after, 401, "unauthorized")


async def test_refresh_without_a_cookie_unknown_or_expired_is_unauthorized(
    client: httpx.AsyncClient, sign_up: SignUp, database: Database
) -> None:
    account = await sign_up("ana@example.com")
    async with database.session() as session:
        await session.execute(
            update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()

    missing = await client.post(f"{AUTH}/refresh")
    unknown = await refresh_with(client, "made-up-token")
    expired = await refresh_with(client, account.refresh_token)

    assert "No refresh token" in str(problem(missing, 401, "unauthorized")["detail"])
    assert "not valid" in str(problem(unknown, 401, "unauthorized")["detail"])
    assert "expired" in str(problem(expired, 401, "unauthorized")["detail"])


async def test_signout_clears_the_cookie_and_revokes_the_session(
    client: httpx.AsyncClient, sign_up: SignUp
) -> None:
    account = await sign_up("ana@example.com")

    use_cookie(client, account.refresh_token)
    response = await client.post(f"{AUTH}/signout")

    assert response.status_code == 204
    assert 'docchat_refresh=""' in response.headers["set-cookie"]
    problem(await refresh_with(client, account.refresh_token), 401, "unauthorized")


async def test_signout_everywhere_revokes_every_session_of_the_user(
    client: httpx.AsyncClient, sign_up: SignUp
) -> None:
    laptop = await sign_up("ana@example.com")
    phone = await client.post(
        f"{AUTH}/signin", json={"email": "ana@example.com", "password": PASSWORD}
    )
    phone_token = phone.cookies["docchat_refresh"]
    client.cookies.clear()

    response = await client.post(f"{AUTH}/signout", json={"scope": "all"}, headers=laptop.headers)

    assert response.status_code == 204
    problem(await refresh_with(client, laptop.refresh_token), 401, "unauthorized")
    problem(await refresh_with(client, phone_token), 401, "unauthorized")


async def test_signout_without_any_credential_still_succeeds(client: httpx.AsyncClient) -> None:
    assert (await client.post(f"{AUTH}/signout")).status_code == 204
