"""Platform Admin: local login, rate limiting, onboarding, and strict token separation."""

import os
import subprocess
import sys

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cli import CommandError, create_platform_admin
from app.core.enums import SyncStatus
from app.core.passwords import verify_password
from app.models import PlatformAdmin, Student, University
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, BACKEND_DIR, TEST_ENV, Api, bearer

Sessions = async_sessionmaker[AsyncSession]


async def test_login_issues_admin_token_and_records_login(api: Api, sessionmaker: Sessions) -> None:
    token = await api.admin_token()
    assert token.count(".") == 2
    async with sessionmaker() as session:
        admin = await session.scalar(select(PlatformAdmin))
        assert admin is not None
        assert admin.last_login_at is not None
        assert admin.password_hash != ADMIN_PASSWORD
        assert verify_password(ADMIN_PASSWORD, admin.password_hash)


async def test_wrong_password_and_unknown_email_look_identical(api: Api) -> None:
    await api.admin_token()
    wrong = await api.client.post(
        "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": "nope"}
    )
    unknown = await api.client.post(
        "/api/admin/auth/login", json={"email": "ghost@mrsad.example", "password": "nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_login_is_rate_limited(api: Api) -> None:
    await api.admin_token()
    for _ in range(api.settings.admin_login_max_failures):
        response = await api.client.post(
            "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"}
        )
        assert response.status_code == 401
    blocked = await api.client.post(
        "/api/admin/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


async def test_sis_tokens_cannot_use_admin_endpoints(api: Api) -> None:
    await api.onboard()
    for token in (api.sis.director_token(), api.sis.instructor_token()):
        response = await api.client.get("/api/admin/universities", headers=bearer(token))
        assert response.status_code == 401
    missing = await api.client.get("/api/admin/universities")
    assert missing.status_code == 401


async def test_onboarding_creates_tenant_and_runs_first_sync(
    api: Api, sessionmaker: Sessions
) -> None:
    token = await api.admin_token()
    response = await api.client.post(
        "/api/admin/universities",
        headers=bearer(token),
        json={"sis_university_id": "U1", "timezone": "Asia/Beirut"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["university"]["name"] == "Fake University"
    assert body["university"]["last_sync_status"] == "ok"
    assert body["sync"]["status"] == "ok"
    assert body["sync"]["counts"]["students"]["created"] == 4

    async with sessionmaker() as session:
        university = await session.scalar(select(University))
        assert university is not None
        assert university.onboarded_by is not None
        assert len((await session.scalars(select(Student))).all()) == 4

    listed = await api.client.get("/api/admin/universities", headers=bearer(token))
    assert [u["sis_university_id"] for u in listed.json()] == ["U1"]

    duplicate = await api.client.post(
        "/api/admin/universities",
        headers=bearer(token),
        json={"sis_university_id": "U1", "timezone": "Asia/Beirut"},
    )
    assert duplicate.status_code == 409


async def test_onboarding_validation(api: Api) -> None:
    token = await api.admin_token()
    bad_timezone = await api.client.post(
        "/api/admin/universities",
        headers=bearer(token),
        json={"sis_university_id": "U1", "timezone": "Mars/Olympus_Mons"},
    )
    assert bad_timezone.status_code == 422
    assert bad_timezone.json()["error"]["details"][0]["path"] == "body.timezone"

    unknown = await api.client.post(
        "/api/admin/universities",
        headers=bearer(token),
        json={"sis_university_id": "NOPE", "timezone": "UTC"},
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "sis_university_not_found"


async def test_onboarding_still_works_while_the_sis_is_down(api: Api) -> None:
    token = await api.admin_token()
    api.sis.down = True
    response = await api.client.post(
        "/api/admin/universities",
        headers=bearer(token),
        json={"sis_university_id": "U1", "timezone": "UTC"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["university"]["name"] is None
    assert body["sync"]["status"] == "failed"
    assert body["sync"]["error_kind"] == "sis_unavailable"

    api.sis.down = False
    university_id = body["university"]["id"]
    retried = await api.client.post(
        f"/api/admin/universities/{university_id}/sync", headers=bearer(token)
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == SyncStatus.OK.value


async def test_update_university(api: Api) -> None:
    token = await api.admin_token()
    university_id = await api.onboard()
    response = await api.client.patch(
        f"/api/admin/universities/{university_id}",
        headers=bearer(token),
        json={"timezone": "Europe/Paris", "is_active": False},
    )
    assert response.status_code == 200
    assert response.json()["timezone"] == "Europe/Paris"
    assert response.json()["is_active"] is False

    empty = await api.client.patch(
        f"/api/admin/universities/{university_id}", headers=bearer(token), json={}
    )
    assert empty.status_code == 422
    missing = await api.client.patch(
        "/api/admin/universities/00000000-0000-4000-8000-000000000000",
        headers=bearer(token),
        json={"is_active": True},
    )
    assert missing.status_code == 404


async def test_create_platform_admin_validation(sessionmaker: Sessions) -> None:
    with pytest.raises(CommandError, match="at least 12"):
        await create_platform_admin(
            sessionmaker, email="a@b.example", password="short", bcrypt_rounds=4
        )
    with pytest.raises(CommandError, match="Invalid email"):
        await create_platform_admin(
            sessionmaker, email="not-an-email", password="x" * 20, bcrypt_rounds=4
        )
    with pytest.raises(CommandError, match="72 bytes"):
        await create_platform_admin(
            sessionmaker, email="a@b.example", password="é" * 40, bcrypt_rounds=4
        )
    await create_platform_admin(
        sessionmaker, email="A@B.example", password="x" * 20, bcrypt_rounds=4
    )
    with pytest.raises(CommandError, match="already exists"):
        await create_platform_admin(
            sessionmaker, email="a@b.example", password="y" * 20, bcrypt_rounds=4
        )


def test_cli_creates_admin_from_stdin_password() -> None:
    env = {
        **os.environ,
        "DATABASE_URL": TEST_ENV["DATABASE_URL"],
        "SIS_SERVICE_KEY": "cli-test-service-key-0123456789abcdef0123",
        "ADMIN_JWT_SECRET": TEST_ENV["ADMIN_JWT_SECRET"],
        "BCRYPT_ROUNDS": "4",
    }
    command = [sys.executable, "-m", "app.cli", "create-platform-admin", "--email", "cli@x.example"]
    created = subprocess.run(
        [*command, "--password-stdin"],
        cwd=BACKEND_DIR,
        env=env,
        input="cli-password-123456\n",
        capture_output=True,
        text=True,
    )
    assert created.returncode == 0, created.stderr
    assert "Created Platform Admin cli@x.example" in created.stdout
    assert "cli-password" not in created.stdout + created.stderr

    duplicate = subprocess.run(
        [*command, "--password-stdin"],
        cwd=BACKEND_DIR,
        env=env,
        input="cli-password-123456\n",
        capture_output=True,
        text=True,
    )
    assert duplicate.returncode == 1
    assert "already exists" in duplicate.stderr
