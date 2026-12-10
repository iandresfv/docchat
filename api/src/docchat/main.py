from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from starlette.middleware.sessions import SessionMiddleware

from docchat import __version__
from docchat.api.oauth import SESSION_COOKIE, SESSION_PATH, SESSION_TTL_SECONDS, IdentityProviders
from docchat.api.resources import Resources
from docchat.api.router import api_router
from docchat.api.routes import health
from docchat.core.body_limit import BodySizeLimitMiddleware
from docchat.core.errors import register_error_handlers
from docchat.core.logging import configure_logging
from docchat.core.rate_limit import TokenBucket
from docchat.core.request_id import REQUEST_ID_HEADER, RequestIdMiddleware
from docchat.core.security import derived_key
from docchat.core.settings import Settings, get_settings
from docchat.core.throttle import ThrottleMiddleware

# Room for the multipart framing (boundaries and part headers) around an uploaded file.
MULTIPART_HEADROOM_BYTES = 1024 * 1024


def create_app(settings: Settings | None = None, resources: Resources | None = None) -> FastAPI:
    """The API's composition root: settings, long-lived resources, routes and middleware."""
    settings = settings if settings is not None else get_settings()
    configure_logging(settings)
    resources = resources if resources is not None else Resources.from_settings(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await resources.aclose()  # pools close only once requests have drained

    app = FastAPI(title="DocChat API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.resources = resources
    app.state.readiness_checks = resources.readiness_checks()
    app.state.readiness_cache = health.ReadinessCache()
    app.state.identity_providers = IdentityProviders(settings)
    app.include_router(health.router)
    app.include_router(api_router)
    register_error_handlers(app)
    # HTTP metrics by route template (never by raw path, which would carry ids), and /metrics
    # itself. Outside /api/v1: the ingress publishes only the API, Prometheus scrapes the pod.
    Instrumentator(
        should_group_status_codes=False,
        excluded_handlers=["/metrics", "/health", "/ready"],
    ).instrument(app).expose(app, include_in_schema=False)

    # The last middleware added runs first: request id → CORS → throttle → body limit →
    # session → routes. The throttle sits inside CORS, so a browser can read its 429.
    #
    # The session is the provider sign-in's alone: a signed cookie that lives for the minutes
    # between leaving for the provider and coming back, and that the browser sends only to
    # those two routes. Lax, because the way back is a navigation from the provider's site.
    app.add_middleware(
        SessionMiddleware,
        secret_key=derived_key(settings, "docchat oauth session"),
        session_cookie=SESSION_COOKIE,
        max_age=SESSION_TTL_SECONDS,
        path=SESSION_PATH,
        same_site="lax",
        https_only=settings.cookie_secure,
    )
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=settings.max_upload_bytes + MULTIPART_HEADROOM_BYTES,
        file_limit=settings.max_upload_bytes,
    )
    bucket = TokenBucket(
        resources.redis,
        per_minute=settings.rate_limit_requests_per_min,
        burst=settings.rate_limit_burst,
    )
    app.add_middleware(ThrottleMiddleware, bucket=bucket, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
    )
    app.add_middleware(RequestIdMiddleware)
    return app


app = create_app()
