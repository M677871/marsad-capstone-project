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
        options: dict[str, Any] = {"pool_pre_ping": True} if pooled else {"poolclass": NullPool}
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
