"""Test fixtures. Tests run against the REAL pgvector `*_test` database (never the dev DB)."""

import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from dotenv import dotenv_values
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.cli import create_platform_admin
from app.core.config import Settings
from app.core.enums import SyncStatus
from app.main import create_app, utc_now
from app.models import Base, University
from tests.fake_sis import FAKE_SIS_URL, SERVICE_KEY, FakeSIS

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_TEST_FILE = BACKEND_DIR / ".env.test"
ADMIN_EMAIL = "admin@mrsad.example"
ADMIN_PASSWORD = "correct-horse-battery-staple"


def _load_test_env() -> dict[str, str]:
    if not ENV_TEST_FILE.exists():
        pytest.exit("Missing backend/.env.test — copy .env.test.example and fill it in.", 2)
    values = {key: value for key, value in dotenv_values(ENV_TEST_FILE).items() if value}
    database = values.get("DATABASE_URL", "").rsplit("/", 1)[-1].split("?")[0]
    if not database.endswith("_test"):
        # Safety net: every test deletes all rows in the database it runs against.
        pytest.exit(f"Refusing to run tests against '{database}': DATABASE_URL must be *_test.", 2)
    return values


TEST_ENV = _load_test_env()


def make_settings(**overrides: Any) -> Settings:
    """Settings for tests: the test DB plus a fake SIS unless overridden. Never reads .env."""
    values: dict[str, Any] = {
        "environment": "test",
        "database_url": TEST_ENV["DATABASE_URL"],
        "sis_base_url": FAKE_SIS_URL,
        "sis_service_key": SERVICE_KEY,
        "admin_jwt_secret": TEST_ENV["ADMIN_JWT_SECRET"],
        "bcrypt_rounds": 4,
        "sis_sync_interval_minutes": 0,
        "sis_lazy_sync_min_interval_seconds": 0,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Applies migrations to the test DB once (non-destructive: `alembic upgrade head`)."""
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_ENV["DATABASE_URL"]},
        check=True,
        capture_output=True,
    )


@pytest.fixture(scope="session")
async def engine(migrated_database: None) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(TEST_ENV["DATABASE_URL"])
    yield engine
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean_database(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            await connection.execute(table.delete())


@pytest.fixture
def sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def fake_sis() -> FakeSIS:
    return FakeSIS()


@dataclass
class Api:
    app: FastAPI
    client: httpx.AsyncClient
    settings: Settings
    sis: FakeSIS

    async def onboard(self, sis_university_id: str = "U1", *, sync: bool = True) -> uuid.UUID:
        """Creates a tenant directly and (optionally) runs a successful sync."""
        async with self.app.state.db.sessionmaker() as session:
            university = University(sis_university_id=sis_university_id, timezone="Asia/Beirut")
            session.add(university)
            await session.commit()
        if sync:
            result = await self.app.state.sync_service.sync(university.id)
            assert result.status is SyncStatus.OK, result.error
        return university.id

    async def admin_token(self) -> str:
        await create_platform_admin(
            self.app.state.db.sessionmaker,
            email=ADMIN_EMAIL,
            password=ADMIN_PASSWORD,
            bcrypt_rounds=4,
        )
        response = await self.client.post(
            "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
        )
        assert response.status_code == 200, response.text
        token: str = response.json()["access_token"]
        return token


async def build_api(
    settings: Settings, sis: FakeSIS, *, now: datetime | None = None, pooled: bool = True
) -> AsyncIterator[Api]:
    # A frozen clock where one is given: "what is happening now" is the question this platform
    # is built around, so testing it against the wall clock would make the suite depend on the
    # day of the week.
    clock = (lambda: now) if now is not None else utc_now
    app = create_app(
        settings,
        sis_transport=sis.transport(),
        run_background_tasks=False,
        clock=clock,
        pooled_database=pooled,
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://mrsad.test") as client:
        yield Api(app=app, client=client, settings=settings, sis=sis)
    await app.state.sis_client.aclose()
    await app.state.db.dispose()


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis):
        yield context


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
