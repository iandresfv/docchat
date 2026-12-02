"""Alembic migrations. `docchat migrate` applies them; `make migrate-new m="..."` writes one."""

from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, pool
from sqlalchemy.exc import OperationalError

MIGRATIONS_DIR = Path(__file__).parent


def alembic_config(database_url: str) -> Config:
    """An Alembic configuration that needs no ini file: the image has none."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["database_url"] = database_url
    return config


def head_revision() -> str | None:
    """The newest revision in this code: the schema it expects."""
    return ScriptDirectory.from_config(alembic_config("")).get_current_head()


def current_revision(database_url: str) -> str | None:
    """The revision the database is at; None when unmigrated.

    Raises `OperationalError` while the database does not accept connections.
    """
    engine = create_engine(database_url, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()


def schema_lag(database_url: str, *, expected: str | None) -> str | None:
    """Why the database is not at `expected` yet (unreachable, or another revision); None if it
    is. `expected=None` asks only whether it accepts connections."""
    try:
        current = current_revision(database_url)
    except OperationalError as exc:
        return f"unreachable: {str(exc.orig).strip().splitlines()[0]}"
    if expected is not None and current != expected:
        return f"at revision {current}"
    return None
