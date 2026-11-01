"""End-to-end integration against the REAL running mock SIS (SIS/backend_sis) and its dev seed.

Requires: the SIS API running at SIS_BASE_URL with `npm run db:seed` data, SIS_SERVICE_KEY equal
to the SIS's SERVICE_KEY, and LIVE_SIS_PASSWORD equal to its SEED_PASSWORD (all in .env.test).
Skipped, with the reason shown, when the SIS is unreachable or credentials are missing.
Only read endpoints of the SIS are used here; nothing in the SIS is modified.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest

from app.main import create_app
from tests.conftest import TEST_ENV, Api, bearer, make_settings
from tests.fake_sis import generate_keypair

SIS_URL = TEST_ENV.get("SIS_BASE_URL", "http://localhost:4000").rstrip("/")
SERVICE_KEY = TEST_ENV.get("SIS_SERVICE_KEY", "")
PASSWORD = TEST_ENV.get("LIVE_SIS_PASSWORD", "")
DOMAIN = "demo-university.example"


def _skip_reason() -> str | None:
    if not SERVICE_KEY or not PASSWORD:
        return "SIS_SERVICE_KEY / LIVE_SIS_PASSWORD not set in .env.test"
    try:
        if httpx.get(f"{SIS_URL}/health", timeout=3).status_code != 200:
            return f"mock SIS at {SIS_URL} is not healthy"
    except httpx.HTTPError:
        return f"mock SIS at {SIS_URL} is not reachable (start SIS/backend_sis: npm run dev)"
    return None


_REASON = _skip_reason()
pytestmark = [pytest.mark.sis_live, pytest.mark.skipif(_REASON is not None, reason=_REASON or "")]


async def sis_login(email: str) -> dict[str, str]:
    async with httpx.AsyncClient(base_url=SIS_URL) as client:
        response = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    if response.status_code != 200:
        pytest.skip(f"Seed account {email} cannot log in to the SIS ({response.status_code})")
    body = response.json()
    return {"token": body["token"], "university_id": body["user"]["university_id"]}


@dataclass
class Live:
    api: Api
    university_sis_id: str
    admin: str


@pytest.fixture
async def live() -> AsyncIterator[Live]:
    settings = make_settings(sis_base_url=SIS_URL, sis_service_key=SERVICE_KEY)
    app = create_app(settings, run_background_tasks=False)  # real HTTP to the real SIS
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://mrsad.test") as client:
        api = Api(app=app, client=client, settings=settings, sis=None)  # type: ignore[arg-type]
        director = await sis_login(f"director@{DOMAIN}")
        yield Live(
            api=api, university_sis_id=director["university_id"], admin=await api.admin_token()
        )
    await app.state.sis_client.aclose()
    await app.state.db.dispose()


async def expected_counts(university_id: str) -> dict[str, int]:
    """Counts read straight from the SIS API, independent of Mrsad's sync code."""
    headers = {"X-Service-Key": SERVICE_KEY}
    async with httpx.AsyncClient(base_url=SIS_URL, headers=headers) as sis:

        async def get(path: str) -> list[dict[str, str]]:
            response = await sis.get(path)
            response.raise_for_status()
            data: list[dict[str, str]] = response.json()
            return data

        students = await get(f"/universities/{university_id}/students")
        instructors = await get(f"/universities/{university_id}/instructors")
        courses = await get(f"/universities/{university_id}/courses")
        semesters = await get(f"/semesters?university_id={university_id}")
        sections = [s for c in courses for s in await get(f"/courses/{c['id']}/sections")]
        schedules = sum([len(await get(f"/sections/{s['id']}/schedule")) for s in sections])
        roster = sum([len(await get(f"/sections/{s['id']}/roster")) for s in sections])
        assigned = sum(
            [len(await get(f"/instructors/{i['id']}/assigned-sections")) for i in instructors]
        )
    return {
        "semesters": len(semesters),
        "students": len(students),
        "instructors": len(instructors),
        "courses": len(courses),
        "sections": len(sections),
        "schedules": schedules,
        "instructor_assignments": assigned,
        "enrollments": roster,
    }


async def sis_university_name(university_id: str) -> str:
    async with httpx.AsyncClient(base_url=SIS_URL, headers={"X-Service-Key": SERVICE_KEY}) as sis:
        response = await sis.get(f"/universities/{university_id}")
        response.raise_for_status()
        name: str = response.json()["name"]
        return name


async def onboard(live: Live) -> dict[str, object]:
    response = await live.api.client.post(
        "/api/admin/universities",
        headers=bearer(live.admin),
        json={"sis_university_id": live.university_sis_id, "timezone": "Asia/Beirut"},
    )
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def test_onboarding_syncs_the_real_sis_roster(live: Live) -> None:
    body = await onboard(live)
    sync = body["sync"]
    assert isinstance(sync, dict)
    assert sync["status"] == "ok", sync
    created = {name: counts["created"] for name, counts in sync["counts"].items()}
    assert created == await expected_counts(live.university_sis_id)
    # The name is whatever the SIS currently says it is (directors can rename it).
    assert body["university"]["name"] == await sis_university_name(live.university_sis_id)  # type: ignore[index]

    # A second sync against the unchanged SIS changes nothing.
    university_id = body["university"]["id"]  # type: ignore[index]
    again = await live.api.client.post(
        f"/api/admin/universities/{university_id}/sync", headers=bearer(live.admin)
    )
    assert again.status_code == 200
    assert all(
        c == {"created": 0, "updated": 0, "removed": 0} for c in again.json()["counts"].values()
    )


async def test_real_sis_tokens_work_on_api_me(live: Live) -> None:
    await onboard(live)

    instructor = await sis_login(f"ahmad.khalil@{DOMAIN}")
    me = await live.api.client.get("/api/me", headers=bearer(instructor["token"]))
    assert me.status_code == 200, me.text
    assert me.json()["role"] == "instructor"
    assert me.json()["profile"]["name"] == "Dr. Ahmad Khalil"

    student = await sis_login(f"sara.nassar@{DOMAIN}")
    me = await live.api.client.get("/api/me", headers=bearer(student["token"]))
    assert me.status_code == 200, me.text
    assert me.json()["profile"]["type"] == "student"
    assert me.json()["profile"]["name"] == "Sara Nassar"

    director = await sis_login(f"director@{DOMAIN}")
    me = await live.api.client.get("/api/me", headers=bearer(director["token"]))
    assert me.status_code == 200, me.text
    assert me.json()["profile"] == {"type": "director", "name": "Dana Haddad"}


async def test_tokens_are_refused_on_the_wrong_route_type(live: Live) -> None:
    await onboard(live)
    sis_token = (await sis_login(f"director@{DOMAIN}"))["token"]

    admin_on_university_route = await live.api.client.get("/api/me", headers=bearer(live.admin))
    assert admin_on_university_route.status_code == 401

    sis_on_admin_route = await live.api.client.get(
        "/api/admin/universities", headers=bearer(sis_token)
    )
    assert sis_on_admin_route.status_code == 401


async def test_forged_token_is_rejected_against_the_real_public_key(live: Live) -> None:
    await onboard(live)
    instructor = await sis_login(f"ahmad.khalil@{DOMAIN}")
    claims = jwt.decode(instructor["token"], options={"verify_signature": False})
    now = datetime.now(UTC)
    forged = jwt.encode(
        {**claims, "role": "director", "iat": now, "exp": now + timedelta(hours=1)},
        generate_keypair()[0],
        algorithm="RS256",
    )
    response = await live.api.client.get("/api/me", headers=bearer(forged))
    assert response.status_code == 401


async def test_branding_and_section_scoping_from_real_data(live: Live) -> None:
    await onboard(live)
    async with httpx.AsyncClient(base_url=SIS_URL) as sis:
        sis_university = (
            await sis.get(
                f"/universities/{live.university_sis_id}", headers={"X-Service-Key": SERVICE_KEY}
            )
        ).json()

    student = await sis_login(f"sara.nassar@{DOMAIN}")
    branding = await live.api.client.get("/api/branding", headers=bearer(student["token"]))
    assert branding.status_code == 200
    assert branding.json()["logo_url"] == sis_university["logo_url"]

    async def sections(email: str) -> list[str]:
        token = (await sis_login(email))["token"]
        response = await live.api.client.get("/api/sections", headers=bearer(token))
        assert response.status_code == 200, response.text
        return [f"{s['course']['course_code']}-{s['section_name']}" for s in response.json()]

    assert await sections(f"ahmad.khalil@{DOMAIN}") == ["CS401-A", "CSIS222-A", "CSIS222-B"]
    assert await sections(f"rana.saab@{DOMAIN}") == ["CSIS290-A"]
    assert len(await sections(f"director@{DOMAIN}")) == 4
