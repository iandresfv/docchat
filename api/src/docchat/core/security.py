"""Passwords, access tokens and refresh tokens.

- Passwords are hashed with argon2id (pwdlib), which is slow on purpose: a stolen table of
  hashes costs an attacker a lot of work per guess.
- The access token is a short-lived JWT (HS256): the API checks its signature and expiry without
  a database query.
- The refresh token is an opaque random value; only its sha256 is stored, so a leaked table
  cannot be replayed. sha256 is enough here because the value has 256 bits of entropy: there is
  nothing to guess.
"""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from docchat.core.errors import Unauthorized
from docchat.core.settings import Settings

ALGORITHM = "HS256"
_passwords = PasswordHash.recommended()
# Verified when the email is unknown, so a sign-in takes as long whether or not the account
# exists: the response time does not reveal which emails are registered.
_DUMMY_HASH = _passwords.hash("dummy password for constant-time sign-in")


def hash_password(password: str) -> str:
    return _passwords.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        _passwords.verify(password, _DUMMY_HASH)
        return False
    return _passwords.verify(password, password_hash)


@dataclass(frozen=True, slots=True)
class AccessToken:
    token: str
    expires_in: int  # seconds


def create_access_token(user_id: uuid.UUID, settings: Settings) -> AccessToken:
    now = datetime.now(UTC)
    ttl = settings.jwt_access_ttl_seconds
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(seconds=ttl),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)
    return AccessToken(token, ttl)


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    """The user id in a valid token. Raises `Unauthorized` for a bad signature, an expired
    token, or anything malformed."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            # Pinned: a token cannot pick its own algorithm (the classic "alg: none" attack).
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
        )
        return uuid.UUID(claims["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("The access token has expired.") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise Unauthorized("The access token is invalid.") from exc


def derived_key(settings: Settings, purpose: str) -> str:
    """A key for one purpose, derived from JWT_SECRET: one secret to keep, and nothing signed
    with a derived key can pass for an access token or for another purpose's value."""
    secret = settings.jwt_secret.get_secret_value().encode()
    return hmac.new(secret, purpose.encode(), hashlib.sha256).hexdigest()


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)  # 256 random bits


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
