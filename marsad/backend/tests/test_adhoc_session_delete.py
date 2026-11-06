"""Removing an extra session (spec §4.11 B) once attendance has been taken in it.

Reported 2026-11-05: "Remove" on such a session crashed with a 500 (the attendance session's foreign
key refuses the delete) and the page said it could not reach the API. The attendance taken in it,
and any absence it finalized, must outlive the timetable entry: the API now answers 409
`attendance_taken` and keeps both. Real `mrsad_test` database; a frozen Saturday clock, so the
extra session is the one happening now.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models import AdhocAttendanceSession, AttendanceSession, CourseSection
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_sis import FakeSIS

#: Saturday 2026-09-26, 12:00 in Asia/Beirut: nothing is on the weekly timetable.
SATURDAY_NOON = datetime(2026, 9, 26, 9, 0, tzinfo=UTC)


@pytest.fixture
async def saturday(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=SATURDAY_NOON):
        await context.onboard()
        yield context


async def add_extra_session(api: Api) -> str:
    async with api.app.state.db.sessionmaker() as session:
        section = await session.scalar(
            select(CourseSection).where(CourseSection.sis_section_id == "S1")
        )
    assert section is not None
    created = await api.client.post(
        "/api/adhoc-sessions",
        headers=bearer(api.sis.instructor_token("I1")),
        json={
            "section_id": str(section.id),
            "date": "2026-09-26",
            "start_time": "11:30",
            "end_time": "13:00",
        },
    )
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


async def take_attendance(api: Api) -> str:
    headers = bearer(api.sis.instructor_token("I1"))
    current = await api.client.get("/api/attendance/current", headers=headers)
    assert current.status_code == 200, current.text
    started = await api.client.post(
        "/api/attendance/sessions",
        headers=headers,
        json={"session_key": current.json()["session"]["key"]},
    )
    assert started.status_code == 201, started.text
    return str(started.json()["session"]["id"])


async def remove(api: Api, adhoc_id: str) -> tuple[int, dict]:
    response = await api.client.delete(
        f"/api/adhoc-sessions/{adhoc_id}", headers=bearer(api.sis.instructor_token("I1"))
    )
    return response.status_code, (response.json() if response.content else {})


async def test_an_extra_session_without_attendance_is_removed(saturday: Api) -> None:
    adhoc_id = await add_extra_session(saturday)
    status, _ = await remove(saturday, adhoc_id)
    assert status == 204
    async with saturday.app.state.db.sessionmaker() as session:
        assert await session.get(AdhocAttendanceSession, uuid.UUID(adhoc_id)) is None


async def test_an_extra_session_with_attendance_is_kept_and_the_answer_says_why(
    saturday: Api,
) -> None:
    adhoc_id = await add_extra_session(saturday)
    attendance_id = await take_attendance(saturday)

    status, body = await remove(saturday, adhoc_id)

    assert status == 409
    assert body["error"]["code"] == "attendance_taken"
    assert "cannot be removed" in body["error"]["message"]
    async with saturday.app.state.db.sessionmaker() as session:
        assert await session.get(AdhocAttendanceSession, uuid.UUID(adhoc_id)) is not None
        kept = await session.get(AttendanceSession, uuid.UUID(attendance_id))
        assert kept is not None
        assert kept.adhoc_session_id == uuid.UUID(adhoc_id)


async def test_a_finalized_extra_session_is_kept_too(saturday: Api) -> None:
    adhoc_id = await add_extra_session(saturday)
    attendance_id = await take_attendance(saturday)
    finalized = await saturday.client.post(
        f"/api/attendance/sessions/{attendance_id}/finalize",
        headers=bearer(saturday.sis.instructor_token("I1")),
    )
    assert finalized.status_code == 200, finalized.text

    status, body = await remove(saturday, adhoc_id)

    assert status == 409
    assert body["error"]["code"] == "attendance_taken"


async def test_the_refusal_leaves_the_api_usable(saturday: Api) -> None:
    """After the rollback the same request handler and the next requests work normally."""
    adhoc_id = await add_extra_session(saturday)
    await take_attendance(saturday)
    await remove(saturday, adhoc_id)
    listed = await saturday.client.get(
        "/api/adhoc-sessions?from=2026-09-26", headers=bearer(saturday.sis.instructor_token("I1"))
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [adhoc_id]
