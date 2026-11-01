"""Automation config, drop prompts, and the notifications log, over HTTP (spec §4.6).

The drop tests are the important ones. They check the property the spec calls out by name:

> a student "dropped in Mrsad but still enrolled in the SIS" is a data-integrity problem

so **the SIS is written first**, and if it refuses, nothing local changes at all.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import (
    AttendanceSessionStatus,
    AttendanceStatus,
    DropPromptStatus,
    EnrollmentStatus,
    NotificationType,
    SessionSource,
)
from app.models import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    Attendance,
    AttendanceSession,
    Course,
    CourseSection,
    DropDecisionPrompt,
    ManualOverrideLog,
    NotificationLog,
    SectionEnrollment,
    Student,
)
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_sis import FakeSIS

DAY = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DAY):
        await context.onboard()
        yield context


async def course_id(api: Api, code: str = "CSIS222") -> uuid.UUID:
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == code))
        return course.id


async def make_prompt(api: Api, *, count: int = 6) -> DropDecisionPrompt:
    """A pending prompt for ST1 in CSIS222-A, as the state machine would have created."""
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        section = await session.scalar(
            select(CourseSection).where(
                CourseSection.course_id == course.id, CourseSection.section_name == "A"
            )
        )
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        prompt = DropDecisionPrompt(
            student_id=student.id,
            course_id=course.id,
            section_id=section.id,
            semester_id=section.semester_id,
            absence_count=count,
        )
        session.add(prompt)
        session.add(
            AbsenceAutomationState(
                student_id=student.id,
                course_id=course.id,
                semester_id=section.semester_id,
                section_id=section.id,
            )
        )
        await session.commit()
        await session.refresh(prompt)
        return prompt


# -- configuration --------------------------------------------------------------------------------


async def test_a_course_with_no_config_reports_the_specs_defaults(api: Api) -> None:
    response = await api.client.get(
        f"/api/courses/{await course_id(api)}/automation-config",
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["warning_threshold"], body["drop_threshold"], body["re_ask_interval"]) == (3, 6, 1)
    assert body["is_default"] is True


async def test_a_director_sets_the_thresholds(api: Api) -> None:
    cid = await course_id(api)
    response = await api.client.put(
        f"/api/courses/{cid}/automation-config",
        json={"warning_threshold": 4, "drop_threshold": 8, "re_ask_interval": 2},
        headers=bearer(api.sis.director_token()),
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_default"] is False
    assert response.json()["updated_by"] == "USR-DIR"

    async with api.app.state.db.sessionmaker() as session:
        config = await session.scalar(select(AbsenceAutomationConfig))
    assert (config.warning_threshold, config.drop_threshold, config.re_ask_interval) == (4, 8, 2)


async def test_an_instructor_cannot_change_the_thresholds(api: Api) -> None:
    """They decide who gets dropped, so they are the director's to set."""
    response = await api.client.put(
        f"/api/courses/{await course_id(api)}/automation-config",
        json={"warning_threshold": 1, "drop_threshold": 2, "re_ask_interval": 1},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 403


async def test_a_drop_threshold_below_the_warning_is_refused(api: Api) -> None:
    response = await api.client.put(
        f"/api/courses/{await course_id(api)}/automation-config",
        json={"warning_threshold": 6, "drop_threshold": 3, "re_ask_interval": 1},
        headers=bearer(api.sis.director_token()),
    )
    assert response.status_code == 422


async def test_another_universitys_course_is_not_found(api: Api) -> None:
    response = await api.client.get(
        f"/api/courses/{uuid.uuid4()}/automation-config",
        headers=bearer(api.sis.director_token()),
    )
    assert response.status_code == 404


# -- prompts --------------------------------------------------------------------------------------


async def test_a_prompt_carries_the_specs_question(api: Api) -> None:
    await make_prompt(api, count=6)
    response = await api.client.get(
        "/api/drop-prompts", headers=bearer(api.sis.instructor_token("I1"))
    )
    assert response.status_code == 200
    [prompt] = response.json()
    assert prompt["absence_count"] == 6
    assert prompt["message"] == (
        "Student 1 has reached 6 absences in DS. Drop this student from the course?"
    )


async def test_prompts_are_scoped_to_what_the_caller_teaches(api: Api) -> None:
    await make_prompt(api)
    mine = await api.client.get("/api/drop-prompts", headers=bearer(api.sis.instructor_token("I1")))
    theirs = await api.client.get(
        "/api/drop-prompts", headers=bearer(api.sis.instructor_token("I2"))
    )
    assert len(mine.json()) == 1
    assert theirs.json() == []


async def test_a_student_cannot_see_drop_prompts(api: Api) -> None:
    await make_prompt(api)
    response = await api.client.get("/api/drop-prompts", headers=bearer(api.sis.student_token()))
    assert response.status_code == 403


# -- Yes: the SIS write path ----------------------------------------------------------------------


async def test_yes_drops_in_the_sis_first_and_then_in_mrsad(api: Api) -> None:
    prompt = await make_prompt(api)
    response = await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision",
        json={"decision": "yes", "reason": "repeatedly absent"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    assert response.json()["dropped"] is True

    # The SIS was actually called, and it is the system of record.
    assert api.sis.dropped == [("S1", "ST1")]
    assert "ST1" not in api.sis.data["rosters"]["S1"]

    async with api.app.state.db.sessionmaker() as session:
        stored = await session.get(DropDecisionPrompt, prompt.id)
        enrollment = await session.scalar(
            select(SectionEnrollment).where(
                SectionEnrollment.student_id == prompt.student_id,
                SectionEnrollment.section_id == prompt.section_id,
            )
        )
        state = await session.scalar(select(AbsenceAutomationState))
        log = await session.scalar(
            select(ManualOverrideLog).where(ManualOverrideLog.action_type == "drop_enrollment")
        )
    assert stored.status is DropPromptStatus.YES
    assert stored.decided_by == "USR-I1"
    assert enrollment.status is EnrollmentStatus.DROPPED
    assert state.dropped_at is not None
    assert log is not None
    assert log.reason == "repeatedly absent"
    assert log.details["order"] == "sis_first_then_mrsad"


async def test_when_the_sis_refuses_nothing_changes_in_mrsad(api: Api) -> None:
    """The failure mode the spec names: never dropped locally while still enrolled in the SIS."""
    prompt = await make_prompt(api)
    # Authenticate once first, so the SIS public key is cached: this test is about the DROP
    # failing, not about token verification failing, and those are different code paths.
    await api.client.get("/api/me", headers=bearer(api.sis.instructor_token("I1")))
    api.sis.down = True

    response = await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision",
        json={"decision": "yes"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sis_drop_failed"
    assert "nothing was changed in Mrsad" in response.json()["error"]["message"]

    async with api.app.state.db.sessionmaker() as session:
        stored = await session.get(DropDecisionPrompt, prompt.id)
        enrollment = await session.scalar(
            select(SectionEnrollment).where(
                SectionEnrollment.student_id == prompt.student_id,
                SectionEnrollment.section_id == prompt.section_id,
            )
        )
        state = await session.scalar(select(AbsenceAutomationState))
        log = await session.scalar(
            select(ManualOverrideLog).where(ManualOverrideLog.action_type == "drop_enrollment")
        )
    # The local state is untouched — the student is still enrolled, exactly as in the SIS.
    assert enrollment.status is EnrollmentStatus.ENROLLED
    assert state.dropped_at is None
    assert log is None, "nothing was done, so nothing is logged as done"
    # But the failure is recorded on the prompt, so the instructor can see and retry it.
    assert stored.status is DropPromptStatus.SIS_FAILED
    assert stored.last_error


async def test_a_failed_drop_can_be_retried_once_the_sis_is_back(api: Api) -> None:
    prompt = await make_prompt(api)
    await api.client.get("/api/me", headers=bearer(api.sis.instructor_token("I1")))
    api.sis.down = True
    await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision",
        json={"decision": "yes"},
        headers=bearer(api.sis.instructor_token("I1")),
    )

    api.sis.down = False
    retry = await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision",
        json={"decision": "yes"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["dropped"] is True
    assert api.sis.dropped == [("S1", "ST1")]

    async with api.app.state.db.sessionmaker() as session:
        stored = await session.get(DropDecisionPrompt, prompt.id)
    assert stored.status is DropPromptStatus.YES
    assert stored.last_error is None


async def test_a_decided_prompt_cannot_be_answered_again(api: Api) -> None:
    prompt = await make_prompt(api)
    headers = bearer(api.sis.instructor_token("I1"))
    await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision", json={"decision": "no"}, headers=headers
    )
    again = await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision", json={"decision": "yes"}, headers=headers
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "already_decided"
    assert api.sis.dropped == [], "a second answer must not reach the SIS"


async def test_an_instructor_cannot_answer_another_instructors_prompt(api: Api) -> None:
    prompt = await make_prompt(api)
    response = await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision",
        json={"decision": "yes"},
        headers=bearer(api.sis.instructor_token("I2")),
    )
    assert response.status_code == 404
    assert api.sis.dropped == []


# -- No: the reminder path ------------------------------------------------------------------------


async def test_no_keeps_the_student_and_queues_a_reminder(api: Api) -> None:
    prompt = await make_prompt(api, count=6)
    response = await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision",
        json={"decision": "no", "reason": "spoke to them"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    assert response.json()["dropped"] is False
    assert response.json()["notifications_queued"] == 2  # email and WhatsApp
    assert api.sis.dropped == [], "No must never reach the SIS"

    async with api.app.state.db.sessionmaker() as session:
        stored = await session.get(DropDecisionPrompt, prompt.id)
        state = await session.scalar(select(AbsenceAutomationState))
        enrollment = await session.scalar(
            select(SectionEnrollment).where(
                SectionEnrollment.student_id == prompt.student_id,
                SectionEnrollment.section_id == prompt.section_id,
            )
        )
        notices = list(
            await session.scalars(
                select(NotificationLog).where(
                    NotificationLog.type == NotificationType.DROP_REMINDER
                )
            )
        )
        log = await session.scalar(
            select(ManualOverrideLog).where(ManualOverrideLog.action_type == "drop_declined")
        )
    assert stored.status is DropPromptStatus.NO
    assert enrollment.status is EnrollmentStatus.ENROLLED
    # count_at_last_no is what schedules the next prompt.
    assert state.count_at_last_no == 6
    assert len(notices) == 2
    assert log is not None
    assert log.reason == "spoke to them"


# -- the notifications log ------------------------------------------------------------------------


async def test_the_log_shows_failures(api: Api) -> None:
    prompt = await make_prompt(api)
    await api.client.post(
        f"/api/drop-prompts/{prompt.id}/decision",
        json={"decision": "no"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    response = await api.client.get(
        "/api/notifications", headers=bearer(api.sis.instructor_token("I1"))
    )
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 2
    # No credentials are configured in tests, so both attempts failed and say why.
    assert {row["status"] for row in rows} == {"failed"}
    assert all(row["error"] for row in rows)


async def test_channel_status_names_what_is_missing(api: Api) -> None:
    response = await api.client.get(
        "/api/notifications/channels", headers=bearer(api.sis.instructor_token("I1"))
    )
    assert response.status_code == 200
    channels = {row["name"]: row for row in response.json()}
    assert channels["email"]["configured"] is False
    assert "SMTP_HOST" in channels["email"]["missing"]
    assert "TWILIO_ACCOUNT_SID" in channels["whatsapp"]["missing"]


# -- the whole chain, from Finalize ---------------------------------------------------------------


async def test_finalizing_a_session_runs_the_automation(api: Api) -> None:
    """The real trigger: absences created by Finalize, and the state machine following them."""
    cid = await course_id(api)
    await api.client.put(
        f"/api/courses/{cid}/automation-config",
        json={"warning_threshold": 1, "drop_threshold": 1, "re_ask_interval": 1},
        headers=bearer(api.sis.director_token()),
    )

    async with api.app.state.db.sessionmaker() as session:
        section = await session.scalar(
            select(CourseSection).where(
                CourseSection.course_id == cid, CourseSection.section_name == "A"
            )
        )
        from app.models import Instructor

        instructor = await session.scalar(
            select(Instructor).where(Instructor.sis_instructor_id == "I1")
        )
        attendance = AttendanceSession(
            university_id=section.university_id,
            course_id=cid,
            section_ids=[section.id],
            instructor_id=instructor.id,
            source=SessionSource.SCHEDULE,
            session_date=DAY.date(),
            start_time=DAY,
            end_time=DAY + timedelta(hours=1),
            status=AttendanceSessionStatus.ENDED,
            started_by="USR-I1",
        )
        session.add(attendance)
        await session.commit()
        session_id = attendance.id

    response = await api.client.post(
        f"/api/attendance/sessions/{session_id}/finalize",
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    assert response.json()["absent"] >= 1

    async with api.app.state.db.sessionmaker() as session:
        absences = list(
            await session.scalars(
                select(Attendance).where(Attendance.status == AttendanceStatus.ABSENT)
            )
        )
        warnings = list(
            await session.scalars(
                select(NotificationLog).where(
                    NotificationLog.type == NotificationType.ABSENCE_WARNING
                )
            )
        )
        prompts = list(await session.scalars(select(DropDecisionPrompt)))
    assert len(absences) >= 1
    # Every absent student got a warning (2 recipients x 2 channels each, where an instructor
    # is assigned) and a drop prompt, because both thresholds are 1.
    assert warnings, "finalizing should have queued the warning letters"
    assert len(prompts) == len(absences)
