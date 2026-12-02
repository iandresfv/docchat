import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from docchat.core.errors import Unauthorized
from docchat.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from docchat.core.settings import Settings

USER = uuid.UUID("00000000-0000-4000-8000-0000000000aa")


def test_a_password_verifies_against_its_hash_only() -> None:
    hashed = hash_password("correct horse battery")

    assert hashed.startswith("$argon2id$")
    assert verify_password("correct horse battery", hashed)
    assert not verify_password("wrong horse battery", hashed)


def test_an_unknown_account_never_verifies() -> None:
    assert not verify_password("anything at all", None)


def test_an_access_token_carries_the_user_and_its_lifetime(settings: Settings) -> None:
    token = create_access_token(USER, settings)

    assert token.expires_in == settings.jwt_access_ttl_seconds
    assert decode_access_token(token.token, settings) == USER


def test_an_expired_token_is_rejected(settings: Settings) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    token = jwt.encode(
        {"sub": str(USER), "iat": past, "exp": past + timedelta(minutes=15)},
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )

    with pytest.raises(Unauthorized, match="expired"):
        decode_access_token(token, settings)


@pytest.mark.parametrize(
    ("secret", "algorithm", "claims"),
    [
        ("another-secret-of-at-least-thirty-two-bytes", "HS256", {"sub": str(USER)}),
        ("", "none", {"sub": str(USER)}),
        ("SECRET", "HS256", {}),
        ("SECRET", "HS256", {"sub": "not-a-uuid"}),
    ],
    ids=["wrong-signature", "alg-none", "missing-sub", "malformed-sub"],
)
def test_a_forged_or_malformed_token_is_rejected(
    settings: Settings, secret: str, algorithm: str, claims: dict[str, str]
) -> None:
    now = datetime.now(UTC)
    key = settings.jwt_secret.get_secret_value() if secret == "SECRET" else secret
    token = jwt.encode(
        {**claims, "iat": now, "exp": now + timedelta(minutes=5)}, key, algorithm=algorithm
    )

    with pytest.raises(Unauthorized, match="invalid"):
        decode_access_token(token, settings)


def test_refresh_tokens_are_random_and_stored_as_a_digest() -> None:
    first, second = new_refresh_token(), new_refresh_token()

    assert first != second
    assert len(first) >= 43  # 32 bytes in URL-safe base64
    assert hash_refresh_token(first) == hash_refresh_token(first)
    assert len(hash_refresh_token(first)) == 64 and first not in hash_refresh_token(first)
