"""/api/me, /api/branding, /api/sections, /api/sync, /api/health — federated SIS users."""

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Student, University
from tests.conftest import Api, bearer


async def test_me_for_instructor_student_and_director(api: Api) -> None:
    university_id = await api.onboard()

    instructor = await api.client.get("/api/me", headers=bearer(api.sis.instructor_token("I1")))
    assert instructor.status_code == 200, instructor.text
    body = instructor.json()
    assert body["role"] == "instructor"
    assert body["sis_user_id"] == "USR-I1"
    assert body["university"] == {
        "id": str(university_id),
        "sis_university_id": "U1",
        "name": "Fake University",
        "timezone": "Asia/Beirut",
    }
    assert body["profile"]["type"] == "instructor"
    assert body["profile"]["name"] == "Ian One"

    student = await api.client.get("/api/me", headers=bearer(api.sis.student_token(2)))
    assert student.status_code == 200
    assert student.json()["profile"] | {"id": None} == {
        "type": "student",
        "id": None,
        "sis_student_id": "ST2",
        "name": "Student 2",
        "student_number": "S002",
        "email": "st2@u1.example",
        "status": "active",
    }

    director = await api.client.get("/api/me", headers=bearer(api.sis.director_token()))
    assert director.status_code == 200
    assert director.json()["profile"] == {"type": "director", "name": "Dana Director"}


async def test_me_requires_a_token(api: Api) -> None:
    response = await api.client.get("/api/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_token"
    assert response.headers["www-authenticate"] == "Bearer"


async def test_university_must_be_onboarded_and_active(
    api: Api, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    response = await api.client.get("/api/me", headers=bearer(api.sis.instructor_token()))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "university_not_onboarded"

    await api.onboard()
    async with sessionmaker() as session:
        await session.execute(update(University).values(is_active=False))
        await session.commit()
    response = await api.client.get("/api/me", headers=bearer(api.sis.instructor_token()))
    assert response.status_code == 403


async def test_new_sis_user_is_found_through_a_lazy_sync(api: Api) -> None:
    await api.onboard()
    api.sis.data["students"].append(
        {
            "id": "ST9",
            "user_id": "USR-ST9",
            "university_id": "U1",
            "name": "Newly Enrolled",
            "student_number": "S009",
            "status": "active",
            "email": "st9@u1.example",
            "phone": None,
        }
    )
    response = await api.client.get("/api/me", headers=bearer(api.sis.student_token(9)))
    assert response.status_code == 200, response.text
    assert response.json()["profile"]["name"] == "Newly Enrolled"


async def test_unknown_user_after_sync_is_refused(api: Api) -> None:
    await api.onboard()
    token = api.sis.token("USR-NOBODY", "student")
    response = await api.client.get("/api/me", headers=bearer(token))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "profile_not_found"


async def test_inactive_student_is_refused(
    api: Api, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    await api.onboard()
    async with sessionmaker() as session:
        await session.execute(
            update(Student).where(Student.sis_student_id == "ST1").values(status="inactive")
        )
        await session.commit()
    api.sis.data["students"][0]["status"] = "inactive"
    response = await api.client.get("/api/me", headers=bearer(api.sis.student_token(1)))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_inactive"


async def test_platform_admin_token_cannot_access_university_endpoints(api: Api) -> None:
    await api.onboard()
    admin_token = await api.admin_token()
    for path in ("/api/me", "/api/branding", "/api/sections"):
        response = await api.client.get(path, headers=bearer(admin_token))
        assert response.status_code == 401, path
    response = await api.client.post("/api/sync", headers=bearer(admin_token))
    assert response.status_code == 401


async def test_branding_comes_live_from_the_sis_with_a_short_cache(api: Api) -> None:
    await api.onboard()
    headers = bearer(api.sis.student_token())
    calls_before = api.sis.university_calls

    first = await api.client.get("/api/branding", headers=headers)
    assert first.status_code == 200
    assert first.json()["logo_url"] == "https://cdn.test/u1.svg"
    assert first.json()["name"] == "Fake University"
    await api.client.get("/api/branding", headers=headers)
    assert api.sis.university_calls == calls_before + 1  # second call served from cache

    # During an SIS outage the last value fetched from the SIS keeps the header working.
    api.app.state.branding_service._ttl = 0
    api.sis.down = True
    stale = await api.client.get("/api/branding", headers=headers)
    assert stale.status_code == 200
    assert stale.json()["logo_url"] == "https://cdn.test/u1.svg"


async def test_sections_are_scoped_by_role(api: Api) -> None:
    university_id = await api.onboard()

    async def codes(token: str) -> list[str]:
        response = await api.client.get("/api/sections", headers=bearer(token))
        assert response.status_code == 200, response.text
        return [f"{s['course']['course_code']}-{s['section_name']}" for s in response.json()]

    assert await codes(api.sis.director_token()) == ["CS401-A", "CSIS222-A", "CSIS222-B"]
    assert await codes(api.sis.instructor_token("I1")) == ["CSIS222-A", "CSIS222-B"]
    assert await codes(api.sis.instructor_token("I2")) == ["CS401-A"]
    assert await codes(api.sis.student_token(1)) == ["CS401-A", "CSIS222-A"]
    assert await codes(api.sis.student_token(4)) == ["CSIS222-B"]

    # A student dropped in the SIS no longer sees that section after the next sync.
    api.sis.data["rosters"]["S3"] = ["ST3"]
    await api.app.state.sync_service.sync(university_id)
    assert await codes(api.sis.student_token(1)) == ["CSIS222-A"]


async def test_director_sync_now(api: Api) -> None:
    await api.onboard()
    api.sis.data["courses"][1]["course_name"] = "Machine Learning"
    response = await api.client.post("/api/sync", headers=bearer(api.sis.director_token()))
    assert response.status_code == 200, response.text
    assert response.json()["counts"]["courses"]["updated"] == 1

    forbidden = await api.client.post("/api/sync", headers=bearer(api.sis.instructor_token()))
    assert forbidden.status_code == 403

    api.sis.down = True
    api.app.state.sis_client._public_key_fetched_at = 0  # key stays cached for verification
    failed = await api.client.post("/api/sync", headers=bearer(api.sis.director_token()))
    assert failed.status_code == 502
    assert failed.json()["error"]["code"] == "sis_unavailable"


async def test_health_reports_database_and_sis(api: Api) -> None:
    ok = await api.client.get("/api/health")
    assert ok.status_code == 200
    # Tests never warm the inference pool, and health says exactly that rather than implying
    # either that ML works or that it is misconfigured.
    assert ok.json() == {
        "status": "ok",
        "checks": {
            "database": "ok",
            "sis": "ok",
            "face_recognition": "not_started",
            # No credentials in the test settings. Readiness only: it never degrades "status",
            # because the platform works without email — it just records the letters as failed.
            "email": "not_configured",
            "whatsapp": "not_configured",
        },
    }
    api.sis.down = True
    degraded = await api.client.get("/api/health")
    assert degraded.status_code == 200
    assert degraded.json()["status"] == "degraded"
    assert degraded.json()["checks"]["sis"] == "unreachable"
