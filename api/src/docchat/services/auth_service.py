"""Sign-up, sign-in (with a password or through an identity provider), refresh rotation and
sign-out."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from docchat.core.errors import Conflict, ErrorCode, Unauthorized
from docchat.core.security import (
    AccessToken,
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from docchat.core.settings import Settings
from docchat.db.models import IdentityProvider, User
from docchat.db.repositories.identities import IdentityRepository
from docchat.db.repositories.refresh_tokens import RefreshTokenRepository
from docchat.db.repositories.users import UserRepository

logger = structlog.get_logger("docchat.auth")


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    access: AccessToken
    refresh_token: str  # the raw value, for the cookie; only its hash is stored


@dataclass(frozen=True, slots=True)
class SignedIn:
    user: User
    tokens: IssuedTokens


@dataclass(frozen=True, slots=True)
class ProviderProfile:
    """Who an identity provider says has just signed in. `subject` is the provider's own id for
    the account, and `email` an address the provider has verified: whoever builds a profile
    must refuse an unverified one."""

    provider: IdentityProvider
    subject: str
    email: str
    name: str | None = None
    avatar_url: str | None = None


class EmailNotLinkable(Conflict):
    """The profile's email belongs to an account nobody has proved they own."""


class AuthService:
    """Each method is one transaction: it commits before returning."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        users: UserRepository,
        identities: IdentityRepository,
        tokens: RefreshTokenRepository,
        settings: Settings,
    ) -> None:
        self._session = session
        self._users = users
        self._identities = identities
        self._tokens = tokens
        self._settings = settings

    async def signup(self, email: str, password: str) -> SignedIn:
        # argon2 takes tens of milliseconds of CPU: off the event loop, so other requests go on.
        password_hash = await run_in_threadpool(hash_password, password)
        try:
            user = await self._users.add(email=email, password_hash=password_hash)
        except IntegrityError as exc:
            await self._session.rollback()
            raise Conflict("That email is already registered.", code=ErrorCode.EMAIL_TAKEN) from exc
        tokens = await self._issue(user.id, family_id=uuid.uuid4())
        await self._session.commit()
        logger.info("auth.signup", user_id=str(user.id))
        return SignedIn(user, tokens)

    async def signin(self, email: str, password: str) -> SignedIn:
        user = await self._users.by_email(email)
        hashed = user.password_hash if user else None
        if user is None or not await run_in_threadpool(verify_password, password, hashed):
            # One message for both cases: which emails exist is not the client's business.
            raise Unauthorized("Invalid email or password.", code=ErrorCode.INVALID_CREDENTIALS)
        user.last_login_at = datetime.now(UTC)
        tokens = await self._issue(user.id, family_id=uuid.uuid4())
        await self._session.commit()
        return SignedIn(user, tokens)

    async def signin_with_provider(self, profile: ProviderProfile) -> SignedIn:
        """Sign in the user behind a provider account, creating the user on a first visit.

        A provider account seen before signs in its user, whatever its email is now. A new one
        joins the user who already holds its email when that address is verified (the same
        person arriving through a second provider), and otherwise creates a user. Raises
        `EmailNotLinkable` when the address belongs to a password account that never proved
        it: joining it would hand the account to whoever signed up with someone else's email.
        """
        try:
            user = await self._user_for(profile)
        except IntegrityError:
            # The same first visit ran twice at once and the other one won: its rows are there.
            await self._session.rollback()
            user = await self._user_for(profile)
        user.name = profile.name or user.name
        user.avatar_url = profile.avatar_url or user.avatar_url
        tokens = await self._issue(user.id, family_id=uuid.uuid4())
        await self._session.commit()
        logger.info("auth.provider_signin", user_id=str(user.id), provider=profile.provider.value)
        return SignedIn(user, tokens)

    async def _user_for(self, profile: ProviderProfile) -> User:
        now = datetime.now(UTC)
        identity = await self._identities.find(profile.provider, profile.subject)
        if identity is not None:
            user = await self._users.get(identity.user_id)
            if user is None:  # deleted between the two queries
                raise Unauthorized("The account no longer exists.")
            identity.email = profile.email
            identity.last_login_at = now
        else:
            user = await self._users.by_email(profile.email)
            if user is None:
                user = await self._users.add(
                    email=profile.email, password_hash=None, email_verified=True
                )
                logger.info("auth.signup", user_id=str(user.id), provider=profile.provider.value)
            elif not user.email_verified:
                raise EmailNotLinkable(
                    "That email already has an account that signs in with a password."
                )
            await self._identities.add(
                user_id=user.id,
                provider=profile.provider,
                subject=profile.subject,
                email=profile.email,
                last_login_at=now,
            )
        user.last_login_at = now
        return user

    async def refresh(self, refresh_token: str | None) -> IssuedTokens:
        """Exchange a refresh token for a new access token and the next refresh token."""
        if not refresh_token:
            raise Unauthorized("No refresh token: sign in.")
        token_hash = hash_refresh_token(refresh_token)
        current = await self._tokens.consume(token_hash)
        if current is None:
            known = await self._tokens.find(token_hash)
            if known is not None:
                # A revoked token came back: it was used before, so someone holds a copy. Every
                # token from that sign-in is revoked; the real user signs in again.
                await self._tokens.revoke_family(known.family_id)
                await self._session.commit()
                logger.warning(
                    "auth.refresh_reuse",
                    user_id=str(known.user_id),
                    family_id=str(known.family_id),
                )
                raise Unauthorized("The refresh token was already used: sign in again.")
            raise Unauthorized("The refresh token is not valid: sign in again.")
        if current.expires_at <= datetime.now(UTC):
            await self._session.commit()
            raise Unauthorized("The refresh token has expired: sign in again.")
        tokens = await self._issue(current.user_id, family_id=current.family_id)
        await self._session.commit()
        return tokens

    async def signout(
        self, refresh_token: str | None, *, user_id: uuid.UUID | None, everywhere: bool
    ) -> None:
        """Revoke this sign-in's tokens, or every token the user holds. Never fails: signing out
        twice, or without a token, is fine."""
        if refresh_token:
            known = await self._tokens.find(hash_refresh_token(refresh_token))
            if known is not None:
                await self._tokens.revoke_family(known.family_id)
                user_id = user_id or known.user_id
        if everywhere and user_id is not None:
            await self._tokens.revoke_user(user_id)
        await self._session.commit()

    async def me(self, user_id: uuid.UUID) -> User:
        user = await self._users.get(user_id)
        if user is None:
            raise Unauthorized("The account no longer exists.")
        return user

    async def _issue(self, user_id: uuid.UUID, *, family_id: uuid.UUID) -> IssuedTokens:
        refresh_token = new_refresh_token()
        await self._tokens.add(
            user_id=user_id,
            family_id=family_id,
            token_hash=hash_refresh_token(refresh_token),
            expires_at=datetime.now(UTC)
            + timedelta(seconds=self._settings.jwt_refresh_ttl_seconds),
        )
        return IssuedTokens(create_access_token(user_id, self._settings), refresh_token)
