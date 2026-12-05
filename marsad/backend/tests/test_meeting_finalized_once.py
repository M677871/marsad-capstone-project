"""A class meeting is finalized once (QA B8).

Finalize is the moment a meeting's absences become official. Starting the same meeting again
afterwards used to open a second session whose Finalize counted every absence a second time,
including students the first session had seen. These tests pin the rule: one meeting, one
finalized register, and the pages say so instead of offering "Take attendance" again.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.features.attendance import AttendanceSessionStatus, AttendanceStatus, SessionSource
from app.shared.models_registry import Attendance, AttendanceSession, CourseSection
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool
from tests.fake_sis import FakeSIS

DURING_CLASS = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)


@pytest.fixture
async def taking(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def current(api: Api, token: str) -> dict:
    response = await api.client.get("/api/attendance/current", headers=bearer(token))
    assert response.status_code == 200, response.text
    session = response.json()["session"]
    assert session is not None, "the fake SIS timetable should have a session now"
    return dict(session)


async def start(api: Api, key: str, token: str):  # type: ignore[no-untyped-def]
    return await api.client.post(
        "/api/attendance/sessions", json={"session_key": key}, headers=bearer(token)
    )


async def counts(api: Api) -> tuple[int, int]:
    """(attendance sessions, absence rows) in the whole database."""
    async with api.app.state.db.sessionmaker() as session:
        sessions = await session.scalar(select(func.count(AttendanceSession.id)))
        absences = await session.scalar(
            select(func.count(Attendance.id)).where(Attendance.status == AttendanceStatus.ABSENT)
        )
    return int(sessions or 0), int(absences or 0)


async def test_a_finalized_meeting_cannot_be_started_again(taking: Api) -> None:
    instructor = taking.sis.instructor_token("I1")
    key = (await current(taking, instructor))["key"]
    first = await start(taking, key, instructor)
    assert first.status_code == 201, first.text
    session_id = first.json()["session"]["id"]
    finalized = await taking.client.post(
        f"/api/attendance/sessions/{session_id}/finalize", headers=bearer(instructor)
    )
    assert finalized.status_code == 200, finalized.text
    before = await counts(taking)

    again = await start(taking, key, instructor)

    assert again.status_code == 409, again.text
    assert again.json()["error"]["code"] == "already_finalized"
    assert await counts(taking) == before, "nothing may be created, and no absence counted twice"


async def test_a_director_cannot_start_a_finalized_meeting_either(taking: Api) -> None:
    instructor = taking.sis.instructor_token("I1")
    key = (await current(taking, instructor))["key"]
    session_id = (await start(taking, key, instructor)).json()["session"]["id"]
    await taking.client.post(
        f"/api/attendance/sessions/{session_id}/finalize", headers=bearer(instructor)
    )

    again = await start(taking, key, taking.sis.director_token())

    assert again.status_code == 409, again.text
    assert again.json()["error"]["code"] == "already_finalized"


async def test_the_current_session_says_how_far_its_attendance_has_gone(taking: Api) -> None:
    instructor = taking.sis.instructor_token("I1")
    assert (await current(taking, instructor))["attendance"] is None

    key = (await current(taking, instructor))["key"]
    session_id = (await start(taking, key, instructor)).json()["session"]["id"]
    assert (await current(taking, instructor))["attendance"] == {
        "session_id": session_id,
        "status": "active",
    }

    await taking.client.post(
        f"/api/attendance/sessions/{session_id}/end", headers=bearer(instructor)
    )
    assert (await current(taking, instructor))["attendance"]["status"] == "ended"

    await taking.client.post(
        f"/api/attendance/sessions/{session_id}/finalize", headers=bearer(instructor)
    )
    assert (await current(taking, instructor))["attendance"] == {
        "session_id": session_id,
        "status": "finalized",
    }


async def test_the_dashboard_marks_a_finalized_meeting_for_teachers_only(taking: Api) -> None:
    instructor = taking.sis.instructor_token("I1")
    key = (await current(taking, instructor))["key"]
    session_id = (await start(taking, key, instructor)).json()["session"]["id"]
    await taking.client.post(
        f"/api/attendance/sessions/{session_id}/finalize", headers=bearer(instructor)
    )

    for token in (instructor, taking.sis.director_token()):
        today = await taking.client.get("/api/dashboard/today", headers=bearer(token))
        assert today.status_code == 200, today.text
        meeting = next(s for s in today.json()["sessions"] if s["key"] == key)
        assert meeting["attendance"] == {"session_id": session_id, "status": "finalized"}

    student = await taking.client.get(
        "/api/dashboard/today", headers=bearer(taking.sis.student_token(1))
    )
    assert student.status_code == 200, student.text
    assert all(s["attendance"] is None for s in student.json()["sessions"])


async def test_two_starts_at_once_open_one_session(taking: Api) -> None:
    """A double click, or two devices: one meeting still gets exactly one session (QA P2)."""
    instructor = taking.sis.instructor_token("I1")
    key = (await current(taking, instructor))["key"]

    responses = await asyncio.gather(*(start(taking, key, instructor) for _ in range(4)))

    assert all(r.status_code == 201 for r in responses), [r.text for r in responses]
    assert len({r.json()["session"]["id"] for r in responses}) == 1
    assert (await counts(taking))[0] == 1


async def test_the_database_holds_one_open_session_per_meeting(taking: Api) -> None:
    async with taking.app.state.db.sessionmaker() as session:
        section = await session.scalar(select(CourseSection).limit(1))
        assert section is not None

        def meeting(status: AttendanceSessionStatus) -> AttendanceSession:
            return AttendanceSession(
                id=uuid.uuid4(),
                university_id=section.university_id,
                course_id=section.course_id,
                section_ids=[section.id],
                instructor_id=section.instructor_id,
                source=SessionSource.SCHEDULE,
                session_date=DURING_CLASS.date(),
                start_time=datetime(2026, 9, 21, 5, 0, tzinfo=UTC),
                end_time=datetime(2026, 9, 21, 6, 30, tzinfo=UTC),
                status=status,
                started_by="USR-I1",
            )

        session.add(meeting(AttendanceSessionStatus.ACTIVE))
        await session.commit()
        session.add(meeting(AttendanceSessionStatus.ACTIVE))
        with pytest.raises(IntegrityError):
            await session.commit()
