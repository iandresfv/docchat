import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from docchat.db.base import Base
from docchat.migrations import alembic_config

TABLES = {
    "users",
    "user_identities",
    "refresh_tokens",
    "pdfs",
    "conversations",
    "messages",
    "scores",
    "chunks",
}


def test_the_migrations_create_every_table_the_models_declare(database_url: str) -> None:
    engine = create_engine(database_url)
    with engine.connect() as connection:
        drift = compare_metadata(MigrationContext.configure(connection), Base.metadata)
        tables = set(inspect(connection).get_table_names())
    engine.dispose()

    assert drift == [], "The models and the migrations disagree: run `make migrate-new`."
    assert tables >= TABLES | {"alembic_version"}


def test_downgrading_to_base_and_upgrading_again_is_clean(database_url: str) -> None:
    config = alembic_config(database_url)

    command.downgrade(config, "base")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        assert not TABLES & set(inspect(connection).get_table_names())
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert set(inspect(connection).get_table_names()) >= TABLES
    engine.dispose()


def test_emails_are_unique_regardless_of_case(database_url: str) -> None:
    engine = create_engine(database_url)
    insert = text(
        "INSERT INTO users (id, email, password_hash) VALUES (gen_random_uuid(), :e, 'x')"
    )
    with engine.connect() as connection:
        connection.execute(insert, {"e": "Ana@Example.com"})
        with pytest.raises(IntegrityError):
            connection.execute(insert, {"e": "ana@example.com"})
        connection.rollback()
    engine.dispose()
