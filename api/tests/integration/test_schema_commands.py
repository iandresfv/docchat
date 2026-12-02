import pytest
from alembic import command
from typer.testing import CliRunner

from docchat import cli
from docchat.core.settings import Settings
from docchat.migrations import alembic_config, current_revision, head_revision

runner = CliRunner()
UNREACHABLE = "postgresql+psycopg://docchat:x@127.0.0.1:9/docchat"


def use_database(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    settings = Settings(_env_file=None, database_url=url)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)


def test_migrate_twice_leaves_the_database_at_head(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_database(monkeypatch, database_url)

    for _ in range(2):
        result = runner.invoke(cli.app, ["migrate"])
        assert result.exit_code == 0, result.output

    assert current_revision(database_url) == head_revision()


def test_wait_for_schema_passes_once_the_database_is_at_head(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_database(monkeypatch, database_url)

    result = runner.invoke(cli.app, ["wait-for-schema", "--timeout", "0"])

    assert result.exit_code == 0, result.output
    assert f"schema at {head_revision()}" in result.output


def test_wait_for_schema_gives_up_on_an_unreachable_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_database(monkeypatch, UNREACHABLE)

    result = runner.invoke(cli.app, ["wait-for-schema", "--timeout", "0"])

    assert result.exit_code == 1
    assert "gave up waiting for schema revision" in result.output
    assert "unreachable: connection failed" in result.output


def test_migrate_gives_up_when_the_database_never_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_database(monkeypatch, UNREACHABLE)

    result = runner.invoke(cli.app, ["migrate", "--wait", "0"])

    assert result.exit_code == 1
    assert "gave up waiting for the database: unreachable" in result.output


def test_wait_for_schema_names_the_revision_an_unmigrated_database_is_at(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_database(monkeypatch, database_url)
    command.downgrade(alembic_config(database_url), "base")
    try:
        result = runner.invoke(cli.app, ["wait-for-schema", "--timeout", "0"])
    finally:
        command.upgrade(alembic_config(database_url), "head")

    assert result.exit_code == 1
    assert "at revision None" in result.output
