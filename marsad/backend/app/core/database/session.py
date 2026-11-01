"""Async SQLAlchemy engine and session management. All DB access goes through the ORM."""

from collections.abc import AsyncIterator
from typing import Any

from fastapi import Request
from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


class Database:
    def __init__(self, url: str, *, echo: bool = False, pooled: bool = True) -> None:
        # `pooled=False` (tests only) opens a fresh connection per session. asyncpg ties a
        # connection to the event loop that created it, and the WebSocket tests run the app in a
        # second loop, where a pooled connection from the first would fail in a confusing way.
        options: dict[str, Any] = {"pool_pre_ping": True} if pooled else {"poolclass": NullPool}
        # hide_parameters: SQLAlchemy otherwise puts a statement's bound values into the text of
        # every exception (and into DATABASE_ECHO output). The one place those reach is the
        # application log — via the unhandled-error handler — and the values are exactly the
        # things that must never be there: student names, emails, phone numbers, embeddings.
        self.engine: AsyncEngine = create_async_engine(
            url, echo=echo, hide_parameters=True, **options
        )
        self.sessionmaker: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self.engine, expire_on_commit=False
        )

    async def dispose(self) -> None:
        await self.engine.dispose()


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request; handlers commit explicitly."""
    database: Database = request.app.state.db
    async with database.sessionmaker() as session:
        yield session
