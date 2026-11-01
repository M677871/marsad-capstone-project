"""The API will not start on a database its migrations have not reached, and says what to run.

On 2026-10-07 a development database one migration behind made the API die at startup with a
long traceback about a missing table. These pin the plain refusal that replaced it.
"""

from __future__ import annotations

import logging

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import migrations
from app.core.database.migrations import SchemaBehindError, ensure_schema_current, verdict
from app.main import create_app
from tests.conftest import make_settings
from tests.fake_sis import FakeSIS

HEAD = migrations.code_head()


def test_a_database_at_the_newest_migration_may_be_used() -> None:
    assert verdict(HEAD, HEAD, known=True) is None


def test_a_database_behind_the_code_is_refused_with_the_command_to_run() -> None:
    reason = verdict("ac018e9d954b", HEAD, known=True)
    assert reason is not None
    assert f"at migration ac018e9d954b, but this code needs {HEAD}" in reason
    assert "alembic upgrade head" in reason


def test_a_database_never_migrated_is_refused() -> None:
    reason = verdict(None, HEAD, known=False)
    assert reason is not None
    assert "at migration (none)" in reason


def test_a_migration_this_code_does_not_know_only_warns(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="app")
    assert verdict("ffffffffffff", HEAD, known=False) is None
    assert "does not know" in caplog.text


async def test_the_migrated_test_database_passes(engine: AsyncEngine) -> None:
    await ensure_schema_current(engine)  # conftest migrated it to head


async def test_the_api_will_not_start_on_a_database_behind_its_migrations(
    fake_sis: FakeSIS, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def one_behind(_engine: AsyncEngine) -> str:
        return "ac018e9d954b"

    monkeypatch.setattr(migrations, "database_revision", one_behind)
    app = create_app(make_settings(), sis_transport=fake_sis.transport(), run_background_tasks=True)
    try:
        with pytest.raises(SchemaBehindError, match="alembic upgrade head"):
            async with app.router.lifespan_context(app):
                pass  # pragma: no cover - never reached
    finally:
        await app.state.sis_client.aclose()
        await app.state.db.dispose()
