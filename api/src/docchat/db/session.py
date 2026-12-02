"""Connections to Postgres: an async pool for the API, a blocking one for the worker and the
pgvector adapter.

Both use psycopg 3 and the same URL. The API serves many requests on one event loop, so its
queries must not block it; the worker runs each task on a thread of its own, where plain
blocking calls are simpler and just as fast.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker


class Database:
    """The API's pool. Created once per process at startup and disposed at shutdown."""

    def __init__(self, url: str, *, pool_size: int = 5) -> None:
        # pre_ping replaces a pooled connection that Postgres closed (a restart, an idle timeout)
        # before handing it out, instead of failing the request that drew it.
        self.engine: AsyncEngine = create_async_engine(
            url, pool_size=pool_size, max_overflow=pool_size, pool_pre_ping=True
        )
        # Objects stay readable after commit: a route returns what it just wrote.
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessions() as session:
            yield session

    async def healthcheck(self) -> bool:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True

    async def dispose(self) -> None:
        await self.engine.dispose()


def create_sync_sessions(url: str) -> sessionmaker[Session]:
    """Blocking sessions, for the worker and the pgvector adapter: a small pool."""
    engine: Engine = create_engine(url, pool_size=1, max_overflow=1, pool_pre_ping=True)
    return sessionmaker(engine, expire_on_commit=False)
