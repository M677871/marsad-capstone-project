"""Scheduling: auto-detection, today's dashboard, and ad-hoc sessions (spec §4.11).

Every assertion uses an explicit frozen `now`; nothing here reads the wall clock. The fake SIS
fixture's university is Asia/Beirut (UTC+3 in September), and its schedule is:
  CSIS222 (C1) section A (S1) and section B (S2): Monday 08:00-09:30, same instructor I1
  CS401   (C2) section A (S3):                    Tuesday and Thursday 11:00-12:30, instructor I2
"""

import uuid
from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import SessionSource
from app.core.identity.services.principal import Principal, resolve_principal
from app.features.scheduling.services import current_session, sessions_on, todays_sessions
from app.models import AdhocAttendanceSession, CourseSection, Instructor, Semester
from tests.conftest import Api, bearer
from tests.fake_sis import FakeSIS

Sessions = async_sessionmaker[AsyncSession]

# Monday 2026-09-21, 08:15 in Beirut (UTC+3) — inside the CSIS222 slot.
MONDAY_INSIDE = datetime(2026, 9, 21, 5, 15, tzinfo=UTC)
MONDAY_BEFORE = datetime(2026, 9, 21, 4, 30, tzinfo=UTC)  # 07:30 local
MONDAY_AFTER = datetime(2026, 9, 21, 7, 0, tzinfo=UTC)  # 10:00 local, slot finished
THURSDAY_INSIDE = datetime(2026, 9, 24, 8, 30, tzinfo=UTC)  # 11:30 local
SATURDAY = datetime(2026, 9, 26, 9, 0, tzinfo=UTC)


async def principal_for(api: Api, session: AsyncSession, token_owner: str, role: str) -> Principal:
    from app.core.auth import verify_sis_token

    token = api.sis.token(token_owner, role)
    claims = await verify_sis_token(
        token,
        api.app.state.sis_client,
        issuer=api.settings.sis_jwt_issuer,
        audience=api.settings.sis_jwt_audience,
    )
    return await resolve_principal(session, api.app.state.sync_service, token, claims)


@pytest.fixture
async def synced(api: Api) -> Api:
    await api.onboard()
    return api


async def test_combines_sections_of_one_course_at_the_same_time(
    synced: Api, sessionmaker: Sessions
) -> None:
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        sessions = await sessions_on(session, principal, day=date(2026, 9, 21))

    assert len(sessions) == 1  # S1 and S2 are one combined session, not two
    combined = sessions[0]
    assert combined.course_code == "CSIS222"
    assert [s.section_name for s in combined.sections] == ["A", "B"]
    assert combined.rooms == ("B201", "B202")
    assert combined.source is SessionSource.SCHEDULE
    assert combined.instructor_name == "Ian One"
    # 08:00-09:30 Beirut is 05:00-06:30 UTC.
    assert combined.starts_at == datetime(2026, 9, 21, 5, 0, tzinfo=UTC)
    assert combined.ends_at == datetime(2026, 9, 21, 6, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (MONDAY_BEFORE, "upcoming"),
        (MONDAY_INSIDE, "in_progress"),
        (MONDAY_AFTER, "finished"),
    ],
)
async def test_session_state_against_a_frozen_clock(
    synced: Api, sessionmaker: Sessions, now: datetime, expected: str
) -> None:
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        sessions = await sessions_on(session, principal, day=date(2026, 9, 21))
    assert sessions[0].state(now) == expected


async def test_dashboard_hides_a_session_the_moment_it_ends(
    synced: Api, sessionmaker: Sessions
) -> None:
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        assert len(await todays_sessions(session, principal, now=MONDAY_BEFORE)) == 1
        assert len(await todays_sessions(session, principal, now=MONDAY_INSIDE)) == 1
        assert await todays_sessions(session, principal, now=MONDAY_AFTER) == []


async def test_empty_day_is_genuinely_empty(synced: Api, sessionmaker: Sessions) -> None:
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        assert await todays_sessions(session, principal, now=SATURDAY) == []
        assert await current_session(session, principal, now=SATURDAY) == (None, 0)


async def test_auto_detection_picks_the_session_happening_now(
    synced: Api, sessionmaker: Sessions
) -> None:
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        detected, others = await current_session(session, principal, now=MONDAY_INSIDE)
        assert detected is not None
        assert detected.course_code == "CSIS222"
        assert others == 0
        # Before it starts and after it ends there is nothing to take attendance for.
        assert await current_session(session, principal, now=MONDAY_BEFORE) == (None, 0)
        assert await current_session(session, principal, now=MONDAY_AFTER) == (None, 0)


async def test_each_role_sees_only_its_own_sessions(synced: Api, sessionmaker: Sessions) -> None:
    async with sessionmaker() as session:
        instructor_two = await principal_for(synced, session, "USR-I2", "instructor")
        # I2 teaches CS401 (Tue/Thu), so Monday is empty for them.
        assert await sessions_on(session, instructor_two, day=date(2026, 9, 21)) == []
        thursday = await sessions_on(session, instructor_two, day=date(2026, 9, 24))
        assert [s.course_code for s in thursday] == ["CS401"]

        director = await principal_for(synced, session, "USR-DIR", "director")
        assert [
            s.course_code for s in await sessions_on(session, director, day=date(2026, 9, 21))
        ] == ["CSIS222"]

        # ST1 is enrolled in S1 (CSIS222) and S3 (CS401); ST4 only in S2 (CSIS222).
        student_one = await principal_for(synced, session, "USR-ST1", "student")
        assert [
            s.course_code for s in await sessions_on(session, student_one, day=date(2026, 9, 24))
        ] == ["CS401"]
        student_four = await principal_for(synced, session, "USR-ST4", "student")
        assert await sessions_on(session, student_four, day=date(2026, 9, 24)) == []


async def test_a_session_outside_the_semester_dates_is_ignored(
    synced: Api, sessionmaker: Sessions
) -> None:
    # The fixture semester is 2026-09-14 … 2026-12-31; a Monday after it has no sessions.
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        assert await sessions_on(session, principal, day=date(2027, 1, 4)) == []


async def test_adhoc_sessions_appear_alongside_the_weekly_schedule(
    synced: Api, sessionmaker: Sessions
) -> None:
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        section = await session.scalar(
            select(CourseSection).where(CourseSection.sis_section_id == "S1")
        )
        instructor = await session.scalar(
            select(Instructor).where(Instructor.sis_instructor_id == "I1")
        )
        assert section is not None
        assert instructor is not None
        session.add(
            AdhocAttendanceSession(
                id=uuid.uuid4(),
                section_id=section.id,
                instructor_id=instructor.id,
                session_date=date(2026, 9, 26),  # a Saturday: nothing regular that day
                start_time=time(10, 0),
                end_time=time(11, 30),
            )
        )
        await session.commit()

        saturday = await sessions_on(session, principal, day=date(2026, 9, 26))
        assert len(saturday) == 1
        assert saturday[0].source is SessionSource.ADHOC
        assert saturday[0].adhoc_session_id is not None
        # 10:00 Beirut = 07:00 UTC
        assert saturday[0].starts_at == datetime(2026, 9, 26, 7, 0, tzinfo=UTC)

        detected, _ = await current_session(
            session, principal, now=datetime(2026, 9, 26, 7, 30, tzinfo=UTC)
        )
        assert detected is not None
        assert detected.source is SessionSource.ADHOC


async def test_timezone_of_the_tenant_decides_the_local_day(
    synced: Api, sessionmaker: Sessions
) -> None:
    """22:30 UTC on Sunday is already Monday 01:30 in Beirut, so Monday's day is used."""
    async with sessionmaker() as session:
        principal = await principal_for(synced, session, "USR-I1", "instructor")
        late_sunday_utc = datetime(2026, 9, 20, 22, 30, tzinfo=UTC)
        sessions = await todays_sessions(session, principal, now=late_sunday_utc)
        assert [s.course_code for s in sessions] == ["CSIS222"]
        assert sessions[0].session_date == date(2026, 9, 21)


# --------------------------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------------------------


async def test_dashboard_endpoint(synced: Api) -> None:
    response = await synced.client.get(
        "/api/dashboard/today", headers=bearer(synced.sis.instructor_token("I1"))
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["timezone"] == "Asia/Beirut"
    assert isinstance(body["sessions"], list)  # contents depend on the real clock


async def test_attendance_current_is_for_teaching_roles_only(synced: Api) -> None:
    ok = await synced.client.get(
        "/api/attendance/current", headers=bearer(synced.sis.instructor_token("I1"))
    )
    assert ok.status_code == 200
    assert set(ok.json()) == {"now", "timezone", "session", "other_matches"}

    student = await synced.client.get(
        "/api/attendance/current", headers=bearer(synced.sis.student_token(1))
    )
    assert student.status_code == 403


async def test_adhoc_session_crud_through_the_api(synced: Api, sessionmaker: Sessions) -> None:
    async with sessionmaker() as session:
        section = await session.scalar(
            select(CourseSection).where(CourseSection.sis_section_id == "S1")
        )
        other = await session.scalar(
            select(CourseSection).where(CourseSection.sis_section_id == "S3")
        )
        semester = await session.scalar(select(Semester))
        assert section is not None
        assert other is not None
        assert semester is not None

    headers = bearer(synced.sis.instructor_token("I1"))
    future = "2027-03-01"
    created = await synced.client.post(
        "/api/adhoc-sessions",
        headers=headers,
        json={
            "section_id": str(section.id),
            "date": future,
            "start_time": "10:00",
            "end_time": "11:30",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["course"]["course_code"] == "CSIS222"
    assert created.json()["section"]["section_name"] == "A"

    listed = await synced.client.get(f"/api/adhoc-sessions?from={future}", headers=headers)
    assert [item["id"] for item in listed.json()] == [created.json()["id"]]

    # A section this instructor does not teach is not found for them.
    forbidden = await synced.client.post(
        "/api/adhoc-sessions",
        headers=headers,
        json={
            "section_id": str(other.id),
            "date": future,
            "start_time": "10:00",
            "end_time": "11:30",
        },
    )
    assert forbidden.status_code == 404

    bad_window = await synced.client.post(
        "/api/adhoc-sessions",
        headers=headers,
        json={
            "section_id": str(section.id),
            "date": future,
            "start_time": "11:30",
            "end_time": "10:00",
        },
    )
    assert bad_window.status_code == 422

    in_past = await synced.client.post(
        "/api/adhoc-sessions",
        headers=headers,
        json={
            "section_id": str(section.id),
            "date": "2020-01-01",
            "start_time": "10:00",
            "end_time": "11:30",
        },
    )
    assert in_past.status_code == 422
    assert in_past.json()["error"]["code"] == "date_in_past"

    deleted = await synced.client.delete(
        f"/api/adhoc-sessions/{created.json()['id']}", headers=headers
    )
    assert deleted.status_code == 204
    assert (
        await synced.client.get(f"/api/adhoc-sessions?from={future}", headers=headers)
    ).json() == []


async def test_students_cannot_create_extra_sessions(synced: Api, fake_sis: FakeSIS) -> None:
    async with synced.app.state.db.sessionmaker() as session:
        section = await session.scalar(
            select(CourseSection).where(CourseSection.sis_section_id == "S1")
        )
    assert section is not None
    response = await synced.client.post(
        "/api/adhoc-sessions",
        headers=bearer(fake_sis.student_token(1)),
        json={
            "section_id": str(section.id),
            "date": "2027-03-01",
            "start_time": "10:00",
            "end_time": "11:30",
        },
    )
    assert response.status_code == 403
