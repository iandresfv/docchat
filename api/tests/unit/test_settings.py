import pytest
from pydantic import SecretStr, ValidationError

from docchat.core.settings import Settings


def test_defaults_suit_local_development() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_env == "development"
    assert settings.log_format == "text"
    assert settings.cors_allowed_origins == ["http://localhost:5173"]
    assert settings.max_upload_bytes == 20 * 1024 * 1024
    assert (settings.chunk_size, settings.chunk_overlap) == (1200, 200)


def test_reads_comma_separated_origins_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://a.example, https://b.example")

    settings = Settings(_env_file=None)

    assert settings.cors_allowed_origins == ["https://a.example", "https://b.example"]


def test_rejects_unknown_log_format(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "xml")

    with pytest.raises(ValidationError, match="log_format"):
        Settings(_env_file=None)


def test_production_forbids_wildcard_cors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")

    with pytest.raises(ValidationError, match="cannot contain"):
        Settings(_env_file=None)


def test_chunk_overlap_must_be_smaller_than_the_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHUNK_SIZE", "200")
    monkeypatch.setenv("CHUNK_OVERLAP", "200")

    with pytest.raises(ValidationError, match="CHUNK_OVERLAP must be smaller"):
        Settings(_env_file=None)


def test_production_refuses_the_development_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, app_env="production", cookie_secure=True)


def test_production_refuses_an_insecure_refresh_cookie() -> None:
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret=SecretStr("x" * 48),
            cookie_secure=False,
        )


@pytest.mark.parametrize(
    ("variable", "urls"),
    [
        ("PUBLIC_BASE_URL", {"public_base_url": "http://docchat.example.com"}),
        (
            "API_PUBLIC_URL",
            {
                "public_base_url": "https://docchat.example.com",
                "api_public_url": "http://api.docchat.example.com",
            },
        ),
    ],
)
def test_production_needs_https_public_urls(variable: str, urls: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match=variable):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret=SecretStr("x" * 48),
            cookie_secure=True,
            **urls,  # type: ignore[arg-type]
        )


def test_an_identity_provider_is_offered_once_both_of_its_values_are_set() -> None:
    settings = Settings(
        _env_file=None,
        google_client_id="google-id",
        github_client_id="github-id",
        github_client_secret=SecretStr("github-secret"),
    )

    assert settings.identity_providers == ["github"]


def test_a_deployment_where_nobody_could_sign_in_is_refused() -> None:
    with pytest.raises(ValidationError, match="No sign-in method"):
        Settings(_env_file=None, auth_password_enabled=False)


def test_arms_are_read_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RETRIEVER_ARMS", "mmr_k4, sim_k4")

    assert Settings(_env_file=None).retriever_arms == ["mmr_k4", "sim_k4"]


def test_an_unknown_arm_stops_the_app_with_the_valid_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEMORY_ARMS", "buffer,everything")

    with pytest.raises(ValidationError, match=r"MEMORY_ARMS must name .*unknown: everything"):
        Settings(_env_file=None)


def test_the_default_llm_must_be_enabled() -> None:
    with pytest.raises(ValidationError, match="DEFAULT_LLM"):
        Settings(_env_file=None, default_llm="sonnet-5-5")
