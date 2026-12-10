"""FastAPI dependencies: how a route gets its session, its user and its services.

The API's composition root for one request. `create_app` builds the long-lived `Resources`;
these functions take what a request needs from them and assemble the services. A test swaps a
piece with `app.dependency_overrides` or by passing its own `Resources`.
"""

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.api.oauth import IdentityProviders
from docchat.api.resources import Resources
from docchat.core.errors import ErrorCode, NotFound, Unauthorized
from docchat.core.rate_limit import RateLimiter
from docchat.core.security import decode_access_token
from docchat.core.settings import Settings
from docchat.core.throttle import scope_client_ip, trusted_networks
from docchat.db.repositories.conversations import ConversationRepository
from docchat.db.repositories.experiments import ExperimentRepository
from docchat.db.repositories.identities import IdentityRepository
from docchat.db.repositories.messages import MessageRepository
from docchat.db.repositories.pdfs import PdfRepository
from docchat.db.repositories.refresh_tokens import RefreshTokenRepository
from docchat.db.repositories.scores import ScoreRepository
from docchat.db.repositories.usage import UsageRepository
from docchat.db.repositories.users import UserRepository
from docchat.services.account_service import AccountService
from docchat.services.auth_service import AuthService
from docchat.services.budget_service import BudgetService
from docchat.services.chat_service import ChatService
from docchat.services.conversation_service import ConversationService
from docchat.services.experiments_service import ExperimentsService
from docchat.services.pdf_service import PdfService
from docchat.services.scoring_service import ScoringService


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_resources(request: Request) -> Resources:
    resources: Resources = request.app.state.resources
    return resources


def get_identity_providers(request: Request) -> IdentityProviders:
    providers: IdentityProviders = request.app.state.identity_providers
    return providers


SettingsDep = Annotated[Settings, Depends(get_settings)]
ResourcesDep = Annotated[Resources, Depends(get_resources)]
IdentityProvidersDep = Annotated[IdentityProviders, Depends(get_identity_providers)]


async def get_session(resources: ResourcesDep) -> AsyncIterator[AsyncSession]:
    """One session per request, closed (and its connection returned) when the request ends.
    Services commit; anything left uncommitted is rolled back on close."""
    async with resources.database.session() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]

# auto_error=False: a missing header reaches `current_user_id`, which answers with problem+json.
# Declaring the scheme also gives Swagger UI its Authorize button.
_bearer = HTTPBearer(auto_error=False, description="The access token from sign-in or refresh.")
BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


async def current_user_id(credentials: BearerDep, settings: SettingsDep) -> uuid.UUID:
    """The signed-in user, from the access token alone: no database query."""
    if credentials is None:
        raise Unauthorized("Sign in: the Authorization header is missing.")
    return decode_access_token(credentials.credentials, settings)


async def optional_user_id(credentials: BearerDep, settings: SettingsDep) -> uuid.UUID | None:
    if credentials is None:
        return None
    try:
        return decode_access_token(credentials.credentials, settings)
    except Unauthorized:
        return None


CurrentUserId = Annotated[uuid.UUID, Depends(current_user_id)]
OptionalUserId = Annotated[uuid.UUID | None, Depends(optional_user_id)]


def get_auth_service(session: SessionDep, settings: SettingsDep) -> AuthService:
    return AuthService(
        session=session,
        users=UserRepository(session),
        identities=IdentityRepository(session),
        tokens=RefreshTokenRepository(session),
        settings=settings,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_account_service(session: SessionDep, resources: ResourcesDep) -> AccountService:
    return AccountService(
        session=session,
        users=UserRepository(session),
        pdfs=PdfRepository(session),
        storage=resources.storage,
        index=resources.index,
    )


AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]


def get_pdf_service(
    session: SessionDep, resources: ResourcesDep, settings: SettingsDep
) -> PdfService:
    return PdfService(
        session=session,
        pdfs=PdfRepository(session),
        usage=UsageRepository(session),
        storage=resources.storage,
        extractor=PypdfExtractor(),
        queue=resources.queue,
        index=resources.index,
        settings=settings,
    )


PdfServiceDep = Annotated[PdfService, Depends(get_pdf_service)]


def get_conversation_service(
    session: SessionDep, resources: ResourcesDep, settings: SettingsDep
) -> ConversationService:
    return ConversationService(
        session=session,
        conversations=ConversationRepository(session),
        messages=MessageRepository(session),
        pdfs=PdfRepository(session),
        experiments=ExperimentRepository(session),
        settings=settings,
        rng=resources.rng,
    )


ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]


def get_budget_service(
    session: SessionDep, resources: ResourcesDep, settings: SettingsDep
) -> BudgetService:
    return BudgetService(
        limiter=RateLimiter(resources.redis), usage=UsageRepository(session), settings=settings
    )


BudgetServiceDep = Annotated[BudgetService, Depends(get_budget_service)]


def get_chat_service(
    session: SessionDep, resources: ResourcesDep, budget: BudgetServiceDep
) -> ChatService:
    return ChatService(
        session=session,
        database=resources.database,
        conversations=ConversationRepository(session),
        messages=MessageRepository(session),
        pdfs=PdfRepository(session),
        budget=budget,
        registry=resources.registry,
        graph=resources.graph,
        tracer=resources.tracer,
    )


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]


def get_scoring_service(session: SessionDep, resources: ResourcesDep) -> ScoringService:
    return ScoringService(
        session=session,
        messages=MessageRepository(session),
        scores=ScoreRepository(session),
        tracer=resources.tracer,
    )


ScoringServiceDep = Annotated[ScoringService, Depends(get_scoring_service)]


def get_experiments_service(session: SessionDep) -> ExperimentsService:
    return ExperimentsService(experiments=ExperimentRepository(session))


ExperimentsServiceDep = Annotated[ExperimentsService, Depends(get_experiments_service)]


async def limit_auth_attempts(
    request: Request, resources: ResourcesDep, settings: SettingsDep
) -> None:
    """Per client address: the connection's peer or, behind a trusted proxy, the address that
    proxy reports. Counting by the peer alone would put every visitor in the proxy's bucket."""
    address = scope_client_ip(request.scope, trusted_networks(settings))
    await RateLimiter(resources.redis).hit(
        f"auth:{address}",
        limit=settings.rate_limit_auth_per_min,
        window_seconds=60,
        code=ErrorCode.TOO_MANY_ATTEMPTS,
    )


def require_password_auth(settings: SettingsDep) -> None:
    if not settings.auth_password_enabled:
        raise NotFound("Sign-in with a password is not enabled here.")


async def limit_uploads(
    user_id: CurrentUserId, resources: ResourcesDep, settings: SettingsDep
) -> None:
    await RateLimiter(resources.redis).hit(
        f"uploads:{user_id}",
        limit=settings.rate_limit_uploads_per_hour,
        window_seconds=3600,
        code=ErrorCode.TOO_MANY_UPLOADS,
    )
