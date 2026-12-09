from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from docchat.rag.components.catalog import AXES, arm_ids

DEV_JWT_SECRET = "development-only-secret-do-not-use-in-production"


class Settings(BaseSettings):
    """Process configuration, read from environment variables and an optional `.env` file.

    `.env.example` is the canonical list of variables; keep both in sync.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["debug", "info", "warning", "error"] = "info"
    log_format: Literal["text", "json"] = "text"
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    max_pdf_pages: int = Field(default=200, gt=0)
    chunk_size: int = Field(default=1200, gt=0)
    chunk_overlap: int = Field(default=200, ge=0)

    # Keys are optional so the API starts without them; whatever needs one asks for it with
    # `require_secret`, which names the missing variable.
    anthropic_api_key: SecretStr | None = None
    llm_max_output_tokens: int = Field(default=1024, gt=0)
    # The `buffer` memory's cap on the history it passes, in approximate tokens.
    history_token_budget: int = Field(default=4000, gt=0)
    voyage_api_key: SecretStr | None = None
    embedding_model: str = "voyage-4-lite"
    # Must match the vector index's dimension.
    embedding_dimensions: Literal[256, 512, 1024, 2048] = 1024
    pinecone_api_key: SecretStr | None = None
    pinecone_index_name: str = "docchat"

    # Where the chunks' vectors live: pgvector (the app's own Postgres; works offline) or
    # Pinecone (managed).
    vector_store: Literal["pinecone", "pgvector"] = "pgvector"
    # Where uploaded PDFs live: "s3" (Garage, AWS S3, R2) or "fs" (a local directory).
    storage_backend: Literal["s3", "fs"] = "fs"
    fs_storage_dir: Path = Path("var/storage")
    # The endpoint the API and the worker use, and the one presigned links name, which the
    # browser must reach. Unset means AWS S3 itself.
    s3_endpoint_url: str | None = "http://localhost:3900"
    s3_public_endpoint_url: str | None = None
    s3_bucket: str = "docchat"
    s3_region: str = "garage"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    # How long a download link (the PDF viewer's) stays valid.
    s3_presign_ttl_seconds: int = Field(default=600, gt=0)
    celery_broker_url: str = "redis://localhost:6379/1"
    # The default reaches the dev cluster's Postgres through Tilt's port-forward (15432).
    database_url: str = "postgresql+psycopg://docchat:local-dev-password@localhost:15432/docchat"
    # Rate limits (database 0; the Celery broker uses 1).
    redis_url: str = "redis://localhost:6379/0"

    # Signs the access tokens (HS256). Production refuses the development default.
    jwt_secret: SecretStr = SecretStr(DEV_JWT_SECRET)
    jwt_access_ttl_seconds: int = Field(default=900, gt=0)
    jwt_refresh_ttl_seconds: int = Field(default=7 * 24 * 3600, gt=0)
    # Send the refresh cookie over HTTPS only. Required in production.
    cookie_secure: bool = False
    # Sign-up and sign-in with an email and a password. A public deployment turns it off and
    # takes accounts only from the identity providers below.
    auth_password_enabled: bool = True
    # The origin browsers reach the app at (scheme and host, no path). A provider sign-in ends
    # there, and its callback URL is built from it, never from a request's Host header.
    public_base_url: str = "http://localhost:5173"
    # The origin browsers reach this API at, when it is served from a host of its own; unset,
    # the app's origin proxies /api and the callback URL uses PUBLIC_BASE_URL.
    api_public_url: str | None = None
    # OAuth clients. A provider is offered once both of its values are set.
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None
    # Sign-up, sign-in and provider sign-in attempts per minute, per client address.
    rate_limit_auth_per_min: int = Field(default=5, gt=0)
    # PDF uploads per user and hour.
    rate_limit_uploads_per_hour: int = Field(default=10, gt=0)
    # Pages a user, and every user together, may upload per UTC day: each page is text sent
    # to the embeddings provider. 0 turns the global cap off.
    user_daily_pages: int = Field(default=1_000, gt=0)
    global_daily_pages: int = Field(default=5_000, ge=0)
    # Bytes of PDFs a user may keep at once.
    user_storage_bytes: int = Field(default=200 * 1024 * 1024, gt=0)
    # Questions per user and minute, and per conversation in total (each question adds two
    # messages: it and its answer).
    rate_limit_messages_per_min: int = Field(default=10, gt=0)
    max_messages_per_conversation: int = Field(default=100, ge=2)
    # Input + output tokens a user may spend per UTC day; reported by /usage/me.
    user_daily_token_budget: int = Field(default=300_000, gt=0)
    # What every user together may spend per UTC month, in USD; 0 turns the cap off.
    global_monthly_usd_cap: float = Field(default=20.0, ge=0)
    # Every API request, per user (or per client IP without a token): a token bucket that
    # refills `rate_limit_requests_per_min` a minute and holds up to `rate_limit_burst`.
    rate_limit_requests_per_min: int = Field(default=120, gt=0)
    rate_limit_burst: int = Field(default=40, gt=0)
    # Proxies whose X-Forwarded-For is believed (the ingress controller); anyone else's is
    # ignored, so a client cannot pick the IP it is limited by.
    trusted_proxies: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # The experiment arms a new conversation may get, per axis (rag/components/catalog.py).
    llm_arms: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["haiku-5-5", "haiku-4-5"]
    )
    retriever_arms: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["sim_k4", "mmr_k4", "mmr_k8"]
    )
    memory_arms: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["buffer", "window_6", "summary"]
    )
    default_llm: str = "haiku-5-5"
    # ε-greedy selection of the arms a new conversation gets (rag/selection.py). Disabled, new
    # conversations get DEFAULT_LLM and the first enabled retriever and memory.
    selection_enabled: bool = True
    selection_epsilon: float = Field(default=0.2, ge=0, le=1)
    selection_min_samples: int = Field(default=5, ge=1)

    # Traces in Langfuse. Off, or without keys, nothing is sent.
    langfuse_enabled: bool = False
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"
    # The worker's /metrics port (the API serves /metrics on its own port).
    worker_metrics_port: int = Field(default=9100, gt=0)

    @field_validator(
        "cors_allowed_origins",
        "llm_arms",
        "retriever_arms",
        "memory_arms",
        "trusted_proxies",
        mode="before",
    )
    @classmethod
    def split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def forbid_wildcard_cors_in_production(self) -> Self:
        if self.app_env == "production" and "*" in self.cors_allowed_origins:
            raise ValueError("CORS_ALLOWED_ORIGINS cannot contain '*' in production")
        return self

    @model_validator(mode="after")
    def arms_exist(self) -> Self:
        for axis in AXES:
            enabled = getattr(self, f"{axis}_arms")
            unknown = sorted(set(enabled) - set(arm_ids(axis)))
            if unknown or not enabled:
                raise ValueError(
                    f"{axis.upper()}_ARMS must name one or more of {', '.join(arm_ids(axis))}; "
                    f"unknown: {', '.join(unknown) or 'none'}"
                )
        if self.default_llm not in self.llm_arms:
            raise ValueError("DEFAULT_LLM must be one of LLM_ARMS")
        return self

    @model_validator(mode="after")
    def production_auth_is_safe(self) -> Self:
        if self.app_env != "production":
            return self
        secret = self.jwt_secret.get_secret_value()
        if secret == DEV_JWT_SECRET or len(secret.encode()) < 32:
            raise ValueError("JWT_SECRET must be set to at least 32 random bytes in production")
        if not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production")
        for name, url in (
            ("PUBLIC_BASE_URL", self.public_base_url),
            ("API_PUBLIC_URL", self.api_public_url),
        ):
            if url is not None and not url.startswith("https://"):
                raise ValueError(f"{name} must be an https:// origin in production")
        return self

    @model_validator(mode="after")
    def someone_can_sign_in(self) -> Self:
        if not self.auth_password_enabled and not self.identity_providers:
            raise ValueError(
                "No sign-in method: set AUTH_PASSWORD_ENABLED=true or an OAuth client "
                "(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET, or the GITHUB_ pair)"
            )
        return self

    @property
    def identity_providers(self) -> list[str]:
        """The providers with a complete OAuth client, in the order they are offered."""
        clients = {
            "google": (self.google_client_id, self.google_client_secret),
            "github": (self.github_client_id, self.github_client_secret),
        }
        return [
            name
            for name, (client_id, secret) in clients.items()
            if client_id and secret is not None and secret.get_secret_value()
        ]

    @model_validator(mode="after")
    def pgvector_matches_the_schema(self) -> Self:
        # The chunks table's column is vector(1024); another size needs a migration.
        if self.vector_store == "pgvector" and self.embedding_dimensions != 1024:
            raise ValueError("VECTOR_STORE=pgvector needs EMBEDDING_DIMENSIONS=1024")
        return self

    @model_validator(mode="after")
    def overlap_smaller_than_chunk(self) -> Self:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        return self


class MissingSetting(RuntimeError):
    """A variable that the operation being run needs is not set."""


def require_secret(value: SecretStr | None, env_var: str) -> str:
    if value is None or not value.get_secret_value():
        raise MissingSetting(f"{env_var} is not set; add it to api/.env")
    return value.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()
