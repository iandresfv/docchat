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
    "usage_events",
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


def test_the_usage_ledger_starts_with_the_answers_that_exist(database_url: str) -> None:
    config = alembic_config(database_url)
    command.downgrade(config, "0002")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        user_id, pdf_id, conversation_id = (
            connection.execute(text("SELECT gen_random_uuid()")).scalar_one() for _ in range(3)
        )
        ids = {"u": user_id, "p": pdf_id, "c": conversation_id}
        connection.execute(text("INSERT INTO users (id, email) VALUES (:u, 'a@example.com')"), ids)
        connection.execute(
            text(
                "INSERT INTO pdfs (id, user_id, name, storage_key, size_bytes, status) "
                "VALUES (:p, :u, 'a.pdf', 'k', 1, 'ready')"
            ),
            ids,
        )
        connection.execute(
            text(
                "INSERT INTO conversations (id, pdf_id, user_id, title, llm, retriever, memory, "
                "pinned) VALUES (:c, :p, :u, 't', 'l', 'r', 'm', false)"
            ),
            ids,
        )
        connection.execute(
            text(
                "INSERT INTO messages (id, conversation_id, seq, role, content, usage) VALUES "
                "(gen_random_uuid(), :c, 1, 'human', 'q', 'null'), "
                "(gen_random_uuid(), :c, 2, 'assistant', 'a', "
                """ '{"input_tokens": 100, "output_tokens": 20, "cost_usd": 0.00012}')"""
            ),
            ids,
        )

    command.upgrade(config, "head")

    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT user_id, kind, tokens, pages, cost_usd FROM usage_events")
        ).all()
    engine.dispose()
    assert [(r[0], r[1], r[2], r[3], float(r[4])) for r in rows] == [
        (user_id, "answer", 120, 0, 0.00012)
    ]


def test_failed_pdfs_get_the_code_of_their_stored_message(database_url: str) -> None:
    config = alembic_config(database_url)
    command.downgrade(config, "0004")
    errors = {
        "The PDF has 250 pages; the limit is 200.": (
            "too-many-pages",
            {"pages": 250, "limit": 200},
        ),
        "The PDF is password-protected.": ("pdf-encrypted", None),
        "The file is not a readable PDF.": ("pdf-unreadable", None),
        "The PDF has no text layer; scanned documents are not supported.": (
            "pdf-without-text",
            None,
        ),
        "This PDF could not be indexed because of a problem on our side, not with the file.": (
            "ingestion-failed",
            None,
        ),
        "RateLimitError: 429 from the embeddings provider": (None, None),
    }
    engine = create_engine(database_url)
    with engine.begin() as connection:
        user_id = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        connection.execute(
            text("INSERT INTO users (id, email) VALUES (:u, 'b@example.com')"), {"u": user_id}
        )
        for error in errors:
            connection.execute(
                text(
                    "INSERT INTO pdfs (id, user_id, name, storage_key, size_bytes, status, error) "
                    "VALUES (gen_random_uuid(), :u, 'a.pdf', 'k', 1, 'failed', :e)"
                ),
                {"u": user_id, "e": error},
            )

    command.upgrade(config, "head")

    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT error, error_code, error_params FROM pdfs WHERE user_id = :u"),
            {"u": user_id},
        ).all()
    engine.dispose()
    assert {row[0]: (row[1], row[2]) for row in rows} == errors
