"""Exam proctoring over HTTP (spec §4.5).

Real `mrsad_test` database. The two properties that matter most:

* **the grace window is what decides** who was absent — not an instructor, not a model;
* an exam absence reaches **Phase 7's** notification service and **Phase 7's** §4.6 state
  machine, rather than a second implementation of either.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import (
    ExamStatus,
    NotificationStatus,
    NotificationType,
    PreAttendanceStatus,
    ProctoringEventType,
    RecipientType,
)
from app.features.proctoring.services import exam_absence_service as exam_absences
from app.features.proctoring.services import exam_service
from app.models import (
    CameraToken,
    Course,
    CourseSection,
    DropDecisionPrompt,
    ExamPreAttendance,
    ExamSession,
    NotificationLog,
    ProctoringEvent,
    Student,
)
from app.ticker import close_due_grace_windows, end_overdue_exams
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_sis import FakeSIS

EXAM_TIME = datetime(2026, 9, 21, 9, 0, tzinfo=UTC)


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=EXAM_TIME):
        await context.onboard()
        yield context


async def sections_of(api: Api, code: str = "CSIS222") -> list[uuid.UUID]:
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == code))
        rows = await session.scalars(
            select(CourseSection.id).where(CourseSection.course_id == course.id)
        )
        return list(rows)


async def start_exam(api: Api, *, grace: int = 15, duration: int = 120, **kw) -> dict:
    ids = kw.pop("section_ids", None) or await sections_of(api)
    response = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(sid) for sid in ids],
            "duration_minutes": duration,
            "grace_minutes": grace,
        },
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


async def recognise(api: Api, exam_id: uuid.UUID, student_number: str) -> None:
    """A student is seen by the camera — what the pipeline does on a successful match."""
    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
        student = await session.scalar(
            select(Student).where(Student.student_number == student_number)
        )
        await exam_service.record_recognition(
            session, exam, student_id=student.id, confidence=0.9, now=EXAM_TIME
        )
        await session.commit()


async def close_grace(api: Api, exam_id: uuid.UUID, *, at: datetime | None = None) -> None:
    """Let the ticker close the window, the way it happens in production."""
    async with api.app.state.db.sessionmaker() as session:
        await close_due_grace_windows(
            session,
            hub=api.app.state.event_hub,
            channels=api.app.state.channels,
            sessionmaker=api.app.state.db.sessionmaker,
            now=at or (EXAM_TIME + timedelta(minutes=20)),
        )


# -- starting ---------------------------------------------------------------------------------


async def test_starting_an_exam_opens_pre_attendance_for_the_whole_roster(api: Api) -> None:
    body = await start_exam(api)
    assert body["exam"]["status"] == "pre_attendance"
    assert body["exam"]["roster_count"] > 0
    # Everyone starts pending: nobody is present or absent until the window closes.
    assert body["exam"]["pending_count"] == body["exam"]["roster_count"]
    assert body["exam"]["present_count"] == 0
    assert body["exam"]["absent_count"] == 0
    assert all(student["status"] == "pending" for student in body["students"])


async def test_an_exam_can_span_several_sections(api: Api) -> None:
    ids = await sections_of(api)
    assert len(ids) == 2
    body = await start_exam(api, section_ids=ids)
    assert len(body["exam"]["sections"]) == 2


async def test_a_student_in_two_of_the_exams_sections_is_refused(api: Api) -> None:
    """Nobody can sit two papers at once, and pretending otherwise would misattribute them.

    Keeping just one section would send the absence notice to the wrong instructor and count
    it against the wrong course, which is exactly what spec §4.5 asks to be resolved per
    student. The seeded ST1 is in both CSIS222-A and CS401-A.
    """
    ids = await sections_of(api) + await sections_of(api, "CS401")
    response = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(sid) for sid in ids],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
        headers=bearer(api.sis.director_token()),
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "student_in_two_sections"
    assert response.json()["error"]["details"]["students"]

    async with api.app.state.db.sessionmaker() as session:
        assert list(await session.scalars(select(ExamSession))) == [], "nothing was created"


async def test_a_combined_exam_keeps_each_students_own_course(api: Api) -> None:
    """A hall can hold two courses; each student's notice must follow their own one."""
    csis, cs401 = await sections_of(api), await sections_of(api, "CS401")
    # The seed has every CS401 student also in CSIS222. Drop those students from CSIS222 so the
    # two courses have disjoint rosters and can legitimately share a hall.
    async with api.app.state.db.sessionmaker() as session:
        from app.models import SectionEnrollment

        in_cs401 = set(
            await session.scalars(
                select(SectionEnrollment.student_id).where(SectionEnrollment.section_id.in_(cs401))
            )
        )
        for row in await session.scalars(
            select(SectionEnrollment).where(SectionEnrollment.section_id.in_(csis))
        ):
            if row.student_id in in_cs401:
                await session.delete(row)
        await session.commit()

    response = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(sid) for sid in csis + cs401],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
        headers=bearer(api.sis.director_token()),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert len(body["exam"]["courses"]) == 2
    # Each student carries the course they are actually sitting, not the exam's first one.
    courses = {student["course"]["course_code"] for student in body["students"]}
    assert courses == {"CSIS222", "CS401"}


async def test_a_section_the_caller_does_not_teach_is_refused(api: Api) -> None:
    ids = await sections_of(api, "CS401")  # taught by I2
    response = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(sid) for sid in ids],
            "duration_minutes": 60,
            "grace_minutes": 5,
        },
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 404


async def test_a_student_cannot_start_an_exam(api: Api) -> None:
    ids = await sections_of(api)
    response = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(sid) for sid in ids],
            "duration_minutes": 60,
            "grace_minutes": 5,
        },
        headers=bearer(api.sis.student_token()),
    )
    assert response.status_code == 403


# -- pre-attendance and the grace window --------------------------------------------------------


async def test_a_recognised_student_is_an_arrival_not_yet_a_verdict(api: Api) -> None:
    """During the window, being seen records an arrival; "present" is decided when it closes."""
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    await recognise(api, exam_id, "S001")

    state = await api.client.get(
        f"/api/exams/{exam_id}", headers=bearer(api.sis.instructor_token("I1"))
    )
    student = next(s for s in state.json()["students"] if s["student_number"] == "S001")
    assert student["first_detected_at"] is not None
    assert student["status"] == "pending", "still pending until the window closes"
    assert state.json()["exam"]["present_count"] == 0


async def test_the_first_recognition_wins(api: Api) -> None:
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    await recognise(api, exam_id, "S001")

    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        again = await exam_service.record_recognition(
            session,
            exam,
            student_id=student.id,
            confidence=0.99,
            now=EXAM_TIME + timedelta(minutes=5),
        )
        row = await session.scalar(
            select(ExamPreAttendance).where(ExamPreAttendance.student_id == student.id)
        )
    assert again is None, "a second sighting is not a second arrival"
    assert row.first_detected_at == EXAM_TIME


async def test_the_grace_window_settles_the_register(api: Api) -> None:
    body = await start_exam(api, grace=15)
    exam_id = uuid.UUID(body["exam"]["id"])
    roster = body["exam"]["roster_count"]
    await recognise(api, exam_id, "S001")
    await close_grace(api, exam_id)

    state = await api.client.get(
        f"/api/exams/{exam_id}", headers=bearer(api.sis.instructor_token("I1"))
    )
    exam = state.json()["exam"]
    assert exam["status"] == "monitoring"
    assert exam["present_count"] == 1
    assert exam["absent_count"] == roster - 1
    assert exam["pending_count"] == 0
    assert exam["pre_attendance_closed_at"] is not None


async def test_the_window_does_not_close_early(api: Api) -> None:
    body = await start_exam(api, grace=15)
    exam_id = uuid.UUID(body["exam"]["id"])
    await close_grace(api, exam_id, at=EXAM_TIME + timedelta(minutes=5))

    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
    assert exam.status is ExamStatus.PRE_ATTENDANCE


async def test_an_instructor_can_close_the_window_early(api: Api) -> None:
    body = await start_exam(api, grace=60)
    exam_id = body["exam"]["id"]
    await recognise(api, uuid.UUID(exam_id), "S001")

    response = await api.client.post(
        f"/api/exams/{exam_id}/close-grace", headers=bearer(api.sis.instructor_token("I1"))
    )
    assert response.status_code == 200, response.text
    assert response.json()["exam"]["status"] == "monitoring"
    assert response.json()["exam"]["present_count"] == 1


async def test_closing_the_window_twice_is_refused(api: Api) -> None:
    body = await start_exam(api, grace=0)
    exam_id = body["exam"]["id"]
    headers = bearer(api.sis.instructor_token("I1"))
    await api.client.post(f"/api/exams/{exam_id}/close-grace", headers=headers)
    again = await api.client.post(f"/api/exams/{exam_id}/close-grace", headers=headers)
    assert again.status_code == 409


# -- the absence notice, through Phase 7 ---------------------------------------------------------


async def test_every_absent_student_is_notified_on_both_channels(api: Api) -> None:
    """Spec §4.5: one notice, two recipients, two channels."""
    body = await start_exam(api, grace=15)
    exam_id = uuid.UUID(body["exam"]["id"])
    await recognise(api, exam_id, "S001")
    await close_grace(api, exam_id)

    async with api.app.state.db.sessionmaker() as session:
        notices = list(
            await session.scalars(
                select(NotificationLog).where(NotificationLog.type == NotificationType.EXAM_ABSENCE)
            )
        )
        absent = list(
            await session.scalars(
                select(ExamPreAttendance).where(
                    ExamPreAttendance.exam_session_id == exam_id,
                    ExamPreAttendance.status == PreAttendanceStatus.ABSENT,
                )
            )
        )
    # student + instructor, email + whatsapp, per absent student
    assert len(notices) == len(absent) * 4
    assert {n.recipient_type for n in notices} == {
        RecipientType.STUDENT,
        RecipientType.INSTRUCTOR,
    }
    assert all(row.notified_at is not None for row in absent)


async def test_a_recognised_student_is_never_notified(api: Api) -> None:
    body = await start_exam(api, grace=15)
    exam_id = uuid.UUID(body["exam"]["id"])
    await recognise(api, exam_id, "S001")
    await close_grace(api, exam_id)

    async with api.app.state.db.sessionmaker() as session:
        present = await session.scalar(select(Student).where(Student.student_number == "S001"))
        notices = list(
            await session.scalars(
                select(NotificationLog).where(
                    NotificationLog.type == NotificationType.EXAM_ABSENCE,
                    NotificationLog.related_student_id == present.id,
                )
            )
        )
    assert notices == []


async def test_the_notice_uses_the_specs_wording(api: Api) -> None:
    from app.core.notifications.templates import (
        exam_absence_instructor,
        exam_absence_student,
    )

    student = exam_absence_student(course_name="Data Structures", exam_date="2026-09-21")
    assert student.body == "You were marked absent for the Data Structures exam on 2026-09-21."
    instructor = exam_absence_instructor(
        student_name="Sara",
        student_number="S001",
        course_name="Data Structures",
        exam_date="2026-09-21",
    )
    assert instructor.body == (
        "Sara (S001) was marked absent for the Data Structures exam on 2026-09-21."
    )


async def test_the_notice_is_never_sent_twice(api: Api) -> None:
    """The dedupe key covers re-running the close, however it happens."""
    body = await start_exam(api, grace=15)
    exam_id = uuid.UUID(body["exam"]["id"])
    await close_grace(api, exam_id)

    async with api.app.state.db.sessionmaker() as session:
        before = len(list(await session.scalars(select(NotificationLog))))
        exam = await session.get(ExamSession, exam_id)
        absent = list(
            await session.scalars(
                select(ExamPreAttendance).where(
                    ExamPreAttendance.exam_session_id == exam_id,
                    ExamPreAttendance.status == PreAttendanceStatus.ABSENT,
                )
            )
        )
        await exam_absences.handle_absences(session, exam, absent, now=EXAM_TIME)
        await session.commit()
        after = len(list(await session.scalars(select(NotificationLog))))
    assert after == before


# -- an exam absence is still an absence (D-AUTO-2) -----------------------------------------------


async def test_an_exam_absence_counts_toward_the_course_total(api: Api) -> None:
    from app.features.absence_automation import state_machine as absence_automation

    body = await start_exam(api, grace=15)
    exam_id = uuid.UUID(body["exam"]["id"])
    await close_grace(api, exam_id)

    async with api.app.state.db.sessionmaker() as session:
        row = await session.scalar(
            select(ExamPreAttendance).where(
                ExamPreAttendance.exam_session_id == exam_id,
                ExamPreAttendance.status == PreAttendanceStatus.ABSENT,
            )
        )
        section = await session.get(CourseSection, row.section_id)
        count = await absence_automation.final_absence_count(
            session,
            student_id=row.student_id,
            course_id=row.course_id,
            semester_id=section.semester_id,
        )
    assert count == 1, "missing an exam is an absence in that course"


async def test_an_exam_absence_can_trigger_the_warning_letter(api: Api) -> None:
    """The §4.6 machinery, reached from §4.5 — not a second implementation of it."""
    from app.models import AbsenceAutomationConfig

    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        session.add(
            AbsenceAutomationConfig(
                course_id=course.id,
                warning_threshold=1,
                drop_threshold=1,
                re_ask_interval=1,
                updated_by="USR-DIR",
            )
        )
        await session.commit()

    body = await start_exam(api, grace=15)
    await close_grace(api, uuid.UUID(body["exam"]["id"]))

    async with api.app.state.db.sessionmaker() as session:
        warnings = list(
            await session.scalars(
                select(NotificationLog).where(
                    NotificationLog.type == NotificationType.ABSENCE_WARNING
                )
            )
        )
        prompts = list(await session.scalars(select(DropDecisionPrompt)))
    assert warnings, "an exam absence should reach the warning letter"
    assert prompts, "and the drop prompt, like any other absence"
    # Queuing the letter is not sending it. A row still `pending` after the close means the
    # delivery step never ran for it, and nobody would ever notice — the log would sit there
    # claiming a letter is owed with no one left to send it.
    assert all(row.status is not NotificationStatus.PENDING for row in warnings), (
        "the warning letter was queued but never delivered"
    )
    assert all(
        row.error and "not configured" in row.error
        for row in warnings
        if row.status is NotificationStatus.FAILED
    ), "a failure has to say what is missing"


async def test_the_drop_prompt_from_an_exam_absence_reaches_the_instructor_live(
    api: Api,
) -> None:
    """Spec §4.6: the prompt is a live alert **and** a dashboard item, however the absence arose."""
    from app.models import AbsenceAutomationConfig

    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        session.add(
            AbsenceAutomationConfig(
                course_id=course.id,
                warning_threshold=1,
                drop_threshold=1,
                re_ask_interval=1,
                updated_by="USR-DIR",
            )
        )
        await session.commit()

    published: list[str] = []
    hub = api.app.state.event_hub
    original = hub.publish
    hub.publish = lambda event: (published.append(event.type), original(event))[1]  # type: ignore[method-assign]
    try:
        body = await start_exam(api, grace=15)
        await close_grace(api, uuid.UUID(body["exam"]["id"]))
    finally:
        hub.publish = original  # type: ignore[method-assign]

    assert "drop_prompt.created" in published, (
        "the instructor is alerted for a lecture absence; an exam absence is no different"
    )


# -- ending -----------------------------------------------------------------------------------


async def test_ending_during_the_grace_window_still_settles_the_register(api: Api) -> None:
    """Otherwise a student who never arrived would sit in `pending` and never be told."""
    body = await start_exam(api, grace=60)
    exam_id = body["exam"]["id"]
    response = await api.client.post(
        f"/api/exams/{exam_id}/end", headers=bearer(api.sis.instructor_token("I1"))
    )
    assert response.status_code == 200, response.text
    exam = response.json()["exam"]
    assert exam["status"] == "ended"
    assert exam["pending_count"] == 0
    assert exam["absent_count"] == exam["roster_count"]

    async with api.app.state.db.sessionmaker() as session:
        notices = list(
            await session.scalars(
                select(NotificationLog).where(NotificationLog.type == NotificationType.EXAM_ABSENCE)
            )
        )
    assert notices, "the absences still produce their notices"


async def test_the_ticker_ends_an_exam_past_its_scheduled_end(api: Api) -> None:
    body = await start_exam(api, grace=5, duration=60)
    exam_id = uuid.UUID(body["exam"]["id"])
    await close_grace(api, exam_id, at=EXAM_TIME + timedelta(minutes=10))

    async with api.app.state.db.sessionmaker() as session:
        ended = await end_overdue_exams(
            session,
            hub=api.app.state.event_hub,
            exams=api.app.state.live_exams,
            now=EXAM_TIME + timedelta(minutes=90),
        )
    assert [e.id for e in ended] == [exam_id]

    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
    assert exam.status is ExamStatus.ENDED
    assert exam.ended_at is not None


async def test_the_ticker_leaves_a_running_exam_alone(api: Api) -> None:
    await start_exam(api, grace=5, duration=120)
    async with api.app.state.db.sessionmaker() as session:
        ended = await end_overdue_exams(
            session,
            hub=api.app.state.event_hub,
            exams=api.app.state.live_exams,
            now=EXAM_TIME + timedelta(minutes=30),
        )
    assert ended == []


async def test_ending_twice_is_refused(api: Api) -> None:
    body = await start_exam(api, grace=0)
    exam_id = body["exam"]["id"]
    headers = bearer(api.sis.instructor_token("I1"))
    await api.client.post(f"/api/exams/{exam_id}/end", headers=headers)
    again = await api.client.post(f"/api/exams/{exam_id}/end", headers=headers)
    assert again.status_code == 409


# -- proctoring events and review -----------------------------------------------------------------


async def make_event(api: Api, exam_id: uuid.UUID, *, student_number: str | None = "S001"):
    async with api.app.state.db.sessionmaker() as session:
        student_id = None
        if student_number:
            student = await session.scalar(
                select(Student).where(Student.student_number == student_number)
            )
            student_id = student.id
        event = ProctoringEvent(
            exam_session_id=exam_id,
            student_id=student_id,
            camera_id="front",
            event_type=ProctoringEventType.PHONE_DETECTED,
            confidence=0.82,
            timestamp=EXAM_TIME + timedelta(minutes=30),
            details={"held_seconds": 4.0},
        )
        session.add(event)
        await session.commit()
        return event.id


async def test_an_event_starts_unreviewed(api: Api) -> None:
    """The system never declares cheating; it asks a human to look."""
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    await make_event(api, exam_id)

    response = await api.client.get(
        f"/api/exams/{exam_id}/events", headers=bearer(api.sis.instructor_token("I1"))
    )
    [event] = response.json()
    assert event["review_status"] == "unreviewed"
    assert event["reviewed_by"] is None
    assert event["student_name"] is not None


async def test_an_instructor_confirms_an_event(api: Api) -> None:
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    event_id = await make_event(api, exam_id)

    response = await api.client.patch(
        f"/api/exams/{exam_id}/events/{event_id}",
        json={"review_status": "confirmed"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    assert response.json()["review_status"] == "confirmed"
    assert response.json()["reviewed_by"] == "USR-I1"
    assert response.json()["reviewed_at"] is not None


async def test_an_instructor_dismisses_an_event(api: Api) -> None:
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    event_id = await make_event(api, exam_id)

    response = await api.client.patch(
        f"/api/exams/{exam_id}/events/{event_id}",
        json={"review_status": "dismissed"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.json()["review_status"] == "dismissed"


async def test_an_event_cannot_be_returned_to_unreviewed(api: Api) -> None:
    """The audit trail only moves forwards: who looked, and when."""
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    event_id = await make_event(api, exam_id)
    response = await api.client.patch(
        f"/api/exams/{exam_id}/events/{event_id}",
        json={"review_status": "unreviewed"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 422


async def test_an_unattributed_event_is_kept_not_discarded(api: Api) -> None:
    """A phone nobody is holding is still something a proctor wants to see."""
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    await make_event(api, exam_id, student_number=None)

    response = await api.client.get(
        f"/api/exams/{exam_id}/events", headers=bearer(api.sis.instructor_token("I1"))
    )
    [event] = response.json()
    assert event["student_id"] is None
    assert event["camera_id"] == "front"


async def test_unreviewed_only_filters(api: Api) -> None:
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    first = await make_event(api, exam_id)
    await make_event(api, exam_id, student_number="S002")
    await api.client.patch(
        f"/api/exams/{exam_id}/events/{first}",
        json={"review_status": "dismissed"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    response = await api.client.get(
        f"/api/exams/{exam_id}/events?unreviewed_only=true",
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert len(response.json()) == 1


async def test_an_ended_exam_stays_reachable_until_its_flags_are_reviewed(api: Api) -> None:
    """Ending an exam takes it off the running list; it must not take its flags out of reach."""
    body = await start_exam(api, grace=0)
    exam_id = uuid.UUID(body["exam"]["id"])
    first = await make_event(api, exam_id)
    second = await make_event(api, exam_id, student_number=None)
    headers = bearer(api.sis.instructor_token("I1"))

    running = await api.client.get("/api/exams/awaiting-review", headers=headers)
    assert running.json() == []  # still running: it is on the running list instead

    await api.client.post(f"/api/exams/{exam_id}/end", headers=headers)
    assert (await api.client.get("/api/exams", headers=headers)).json() == []
    [waiting] = (await api.client.get("/api/exams/awaiting-review", headers=headers)).json()
    assert waiting["id"] == str(exam_id)
    assert waiting["status"] == "ended"
    assert waiting["unreviewed_count"] == 2

    # Another instructor's, or a student's, view never includes it.
    other = await api.client.get(
        "/api/exams/awaiting-review", headers=bearer(api.sis.instructor_token("I2"))
    )
    assert other.json() == []
    student = await api.client.get(
        "/api/exams/awaiting-review", headers=bearer(api.sis.student_token(1))
    )
    assert student.status_code == 403

    for event_id, decision in ((first, "confirmed"), (second, "dismissed")):
        reviewed = await api.client.patch(
            f"/api/exams/{exam_id}/events/{event_id}",
            json={"review_status": decision},
            headers=headers,
        )
        assert reviewed.status_code == 200, reviewed.text
    assert (await api.client.get("/api/exams/awaiting-review", headers=headers)).json() == []


async def test_another_instructors_exam_is_not_found(api: Api) -> None:
    body = await start_exam(api)
    response = await api.client.get(
        f"/api/exams/{body['exam']['id']}", headers=bearer(api.sis.instructor_token("I2"))
    )
    assert response.status_code == 404


# -- paired room cameras ---------------------------------------------------------------------------


async def test_a_camera_code_is_shown_once_and_stored_hashed(api: Api) -> None:
    body = await start_exam(api)
    exam_id = body["exam"]["id"]
    response = await api.client.post(
        f"/api/exams/{exam_id}/camera-codes",
        json={"label": "Back of hall"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 201, response.text
    code = response.json()["code"]
    assert len(code) >= 6

    async with api.app.state.db.sessionmaker() as session:
        token = await session.scalar(select(CameraToken))
    assert token.code_hash != code, "the code itself is never stored"
    assert code not in token.code_hash

    listed = await api.client.get(
        f"/api/exams/{exam_id}/camera-codes", headers=bearer(api.sis.instructor_token("I1"))
    )
    assert "code" not in listed.json()[0], "and cannot be read back"


async def test_a_camera_pairs_with_its_code(api: Api) -> None:
    body = await start_exam(api)
    exam_id = body["exam"]["id"]
    issued = await api.client.post(
        f"/api/exams/{exam_id}/camera-codes",
        json={"label": "Back of hall"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    code = issued.json()["code"]

    # No user token: a tablet on a shelf has no SIS account.
    paired = await api.client.post("/api/exams/pair", json={"code": code})
    assert paired.status_code == 200, paired.text
    assert paired.json()["exam_id"] == exam_id
    assert paired.json()["label"] == "Back of hall"
    # It is told how to stream, and nothing about who is in the room.
    assert "students" not in paired.json()
    assert "events" not in paired.json()


async def test_a_wrong_code_is_refused(api: Api) -> None:
    await start_exam(api)
    response = await api.client.post("/api/exams/pair", json={"code": "NOTREAL1"})
    assert response.status_code == 401


async def test_a_code_stops_working_once_it_expires(api: Api) -> None:
    """A pairing code is a credential handed to a device nobody is signed in on.

    Its expiry is the only thing bounding how long that device can keep streaming, so a code
    that outlived its window has to be refused even while the exam is still running.
    """
    body = await start_exam(api, grace=15, duration=8 * 60)
    exam_id = body["exam"]["id"]
    issued = await api.client.post(
        f"/api/exams/{exam_id}/camera-codes",
        json={"label": "Back of hall"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    code = issued.json()["code"]
    assert (await api.client.post("/api/exams/pair", json={"code": code})).status_code == 200

    minutes = api.app.state.settings.camera_code_minutes
    api.app.state.clock = lambda: EXAM_TIME + timedelta(minutes=minutes + 1)
    try:
        response = await api.client.post("/api/exams/pair", json={"code": code})
    finally:
        api.app.state.clock = lambda: EXAM_TIME
    assert response.status_code == 401, "an expired code is not a credential any more"


async def test_a_code_for_an_ended_exam_no_longer_pairs(api: Api) -> None:
    body = await start_exam(api, grace=0)
    exam_id = body["exam"]["id"]
    issued = await api.client.post(
        f"/api/exams/{exam_id}/camera-codes",
        json={"label": "Back"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    await api.client.post(
        f"/api/exams/{exam_id}/end", headers=bearer(api.sis.instructor_token("I1"))
    )
    response = await api.client.post("/api/exams/pair", json={"code": issued.json()["code"]})
    assert response.status_code == 409
