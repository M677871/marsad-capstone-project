from __future__ import annotations

import logging

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import BACKEND_DIR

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
