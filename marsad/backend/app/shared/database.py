"""The ORM base, the engine and sessions, and the start-up check that the schema is current."""

import enum
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from fastapi import Request
from sqlalchemy import DateTime, Enum, MetaData, NullPool, Uuid, func
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.shared.config import BACKEND_DIR

# --- base ----------------------------------------------------------------------------------------

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

SIS_ID_LENGTH = 64
ACTOR_ID_LENGTH = SIS_ID_LENGTH


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        uuid.UUID: Uuid(as_uuid=True),
    }


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


def str_enum[E: enum.StrEnum](enum_cls: type[E], name: str) -> Enum:
    """A VARCHAR + CHECK enum (not a native PG enum), so adding values is a simple migration."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


# --- session -------------------------------------------------------------------------------------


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


# --- migrations ----------------------------------------------------------------------------------

logger = logging.getLogger("app")

UPGRADE_COMMAND = "cd marsad/backend && .venv/Scripts/python -m alembic upgrade head"


class SchemaBehindError(RuntimeError):
    """The database needs migrations this code depends on."""


def _scripts() -> ScriptDirectory:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return ScriptDirectory.from_config(config)


def code_head() -> str | None:
    """The newest migration this code ships."""
    return _scripts().get_current_head()


def is_known(revision: str) -> bool:
    try:
        return _scripts().get_revision(revision) is not None
    except CommandError:
        return False


async def database_revision(engine: AsyncEngine) -> str | None:
    """The revision the database says it is at (None for a database never migrated)."""
    async with engine.connect() as connection:
        return await connection.run_sync(
            lambda sync: MigrationContext.configure(sync).get_current_revision()
        )


def verdict(current: str | None, head: str | None, *, known: bool) -> str | None:
    """None when the database may be used; otherwise the reason it may not, in words."""
    if current == head:
        return None
    if current is not None and not known:
        logger.warning(
            "the database is at migration %s, which this code does not know (its newest is %s); "
            "starting anyway",
            current,
            head,
        )
        return None
    return (
        f"The database is at migration {current or '(none)'}, but this code needs {head}. "
        f"Apply the migrations first: {UPGRADE_COMMAND}"
    )


async def ensure_schema_current(engine: AsyncEngine) -> None:
    current = await database_revision(engine)
    head = code_head()
    reason = verdict(current, head, known=current is not None and is_known(current))
    if reason is not None:
        logger.error(reason)
        raise SchemaBehindError(reason)
