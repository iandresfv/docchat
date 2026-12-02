import logging

from alembic import context
from sqlalchemy import create_engine, pool

from docchat.core.logging import configure_logging
from docchat.core.settings import get_settings
from docchat.db import models  # noqa: F401  (importing the models registers their tables)
from docchat.db.base import Base

config = context.config
# Set by `alembic_config` (the CLI, the tests); the `alembic` command reads the settings.
database_url: str = config.attributes.get("database_url") or get_settings().database_url
if not logging.getLogger().handlers:
    configure_logging(get_settings())


def run_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL instead of running it."""
    context.configure(url=database_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = create_engine(database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
