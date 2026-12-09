import pytest

from docchat.api.oauth import SignInRejected, github_profile, google_profile
from docchat.api.routes.oauth import safe_return_to
from docchat.db.models import IdentityProvider

GOOGLE_CLAIMS = {
    "sub": "1098",
    "email": "ana@example.com",
    "email_verified": True,
    "name": "Ana Soto",
    "picture": "https://lh3.googleusercontent.com/a/photo",
}
GITHUB_USER = {
    "id": 583231,
    "login": "anasoto",
    "name": None,
    "avatar_url": "https://avatars.githubusercontent.com/u/583231",
}


def test_a_google_profile_comes_from_the_id_token_claims() -> None:
    profile = google_profile(GOOGLE_CLAIMS)

    assert profile.provider is IdentityProvider.GOOGLE
    assert (profile.subject, profile.email) == ("1098", "ana@example.com")
    assert (profile.name, profile.avatar_url) == ("Ana Soto", GOOGLE_CLAIMS["picture"])


@pytest.mark.parametrize("claims", [{"email_verified": False}, {"email": ""}])
def test_a_google_email_that_is_missing_or_unverified_is_refused(claims: dict[str, object]) -> None:
    with pytest.raises(SignInRejected) as rejected:
        google_profile(GOOGLE_CLAIMS | claims)

    assert rejected.value.reason == "email-not-verified"


def test_a_github_profile_takes_the_primary_verified_email_and_falls_back_to_the_login() -> None:
    emails = [
        {"email": "old@example.com", "primary": False, "verified": True},
        {"email": "ana@example.com", "primary": True, "verified": True},
    ]

    profile = github_profile(GITHUB_USER, emails)

    assert profile.provider is IdentityProvider.GITHUB
    assert (profile.subject, profile.email, profile.name) == (
        "583231",
        "ana@example.com",
        "anasoto",
    )


def test_a_github_primary_email_that_is_not_verified_is_refused() -> None:
    emails = [
        {"email": "someone-else@example.com", "primary": True, "verified": False},
        {"email": "ana@example.com", "primary": False, "verified": True},
    ]

    with pytest.raises(SignInRejected) as rejected:
        github_profile(GITHUB_USER, emails)

    assert rejected.value.reason == "email-not-verified"


def test_only_an_https_picture_and_a_bounded_name_are_kept() -> None:
    profile = google_profile(GOOGLE_CLAIMS | {"picture": "javascript:alert(1)", "name": "x" * 500})

    assert profile.avatar_url is None
    assert profile.name is not None and len(profile.name) == 200


@pytest.mark.parametrize(
    "value",
    [
        "https://evil.example/steal",
        "//evil.example",
        "/\\evil.example",
        "documents",
        "/documents\nSet-Cookie: x=1",
        "/" + "a" * 600,
        None,
    ],
)
def test_a_return_path_outside_the_app_falls_back_to_the_root(value: object) -> None:
    assert safe_return_to(value) == "/"


def test_a_return_path_inside_the_app_is_kept() -> None:
    assert safe_return_to("/documents?status=ready") == "/documents?status=ready"
