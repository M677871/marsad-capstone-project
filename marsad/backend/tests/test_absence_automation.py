"""The §4.6 absence automation state machine.

Real `mrsad_test` database, real finalized sessions — the trigger is the same one Phase 6 built,
not a stub. Notification *delivery* is not exercised here (that is `test_notifications.py`);
what is checked is when a notice is queued, to whom, with what text, and exactly once.

The centrepiece is `test_the_specs_worked_example`, which walks the scenario the spec spells out
to remove ambiguity, absence by absence.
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
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    RecipientType,
    SessionSource,
)
from app.features.absence_automation import state_machine as absence_automation
from app.models import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    Attendance,
    AttendanceSession,
    Course,
    CourseSection,
    DropDecisionPrompt,
    NotificationLog,
    Student,
)
from tests.conftest import Api, build_api, make_settings
from tests.fake_sis import FakeSIS

DAY = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DAY):
        await context.onboard()
        yield context


async def ids(api: Api) -> dict[str, uuid.UUID]:
    """The seeded course, section and students the automation runs over."""
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        section = await session.scalar(
            select(CourseSection)
            .where(CourseSection.course_id == course.id)
            .order_by(CourseSection.section_name)
        )
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        return {
            "course": course.id,
            "section": section.id,
            "semester": section.semester_id,
            "student": student.id,
        }


async def record_absence(
    api: Api, keys: dict[str, uuid.UUID], *, day: int, students: list[uuid.UUID] | None = None
) -> None:
    """One finalized session in which the student(s) were absent — the real trigger."""
    async with api.app.state.db.sessionmaker() as session:
        attendance = AttendanceSession(
            university_id=(await session.scalar(select(Course))).university_id,
            course_id=keys["course"],
            section_ids=[keys["section"]],
            instructor_id=None,
            source=SessionSource.SCHEDULE,
            session_date=(DAY + timedelta(days=day)).date(),
            start_time=DAY + timedelta(days=day),
            end_time=DAY + timedelta(days=day, hours=1),
            status=AttendanceSessionStatus.FINALIZED,
            started_by="USR-I1",
            finalized_at=DAY + timedelta(days=day, hours=1),
            finalized_by="USR-I1",
        )
        session.add(attendance)
        await session.flush()
        session.add_all(
            Attendance(
                session_id=attendance.id,
                student_id=sid,
                section_id=keys["section"],
                timestamp=DAY + timedelta(days=day, hours=1),
                status=AttendanceStatus.ABSENT,
                confidence=None,
                marked_by="instructor:USR-I1",
            )
            for sid in (students or [keys["student"]])
        )
        await session.commit()


async def run(api: Api, keys: dict[str, uuid.UUID], *, at: datetime | None = None):
    async with api.app.state.db.sessionmaker() as session:
        outcome = await absence_automation.run_for_absence(
            session,
            student_id=keys["student"],
            course_id=keys["course"],
            semester_id=keys["semester"],
            section_id=keys["section"],
            now=at or DAY,
        )
        await session.commit()
        return outcome


async def set_thresholds(api: Api, course_id: uuid.UUID, warning: int, drop: int, re_ask: int):
    async with api.app.state.db.sessionmaker() as session:
        session.add(
            AbsenceAutomationConfig(
                course_id=course_id,
                warning_threshold=warning,
                drop_threshold=drop,
                re_ask_interval=re_ask,
                updated_by="USR-DIR",
            )
        )
        await session.commit()


async def notifications_of(api: Api, type_: NotificationType) -> list[NotificationLog]:
    async with api.app.state.db.sessionmaker() as session:
        rows = await session.scalars(select(NotificationLog).where(NotificationLog.type == type_))
        return list(rows)


async def answer_no(api: Api, prompt_id: uuid.UUID, count: int) -> None:
    """The state change a "No" makes, without going through the API."""
    async with api.app.state.db.sessionmaker() as session:
        prompt = await session.get(DropDecisionPrompt, prompt_id)
        prompt.status = DropPromptStatus.NO
        state = await session.scalar(
            select(AbsenceAutomationState).where(
                AbsenceAutomationState.student_id == prompt.student_id,
                AbsenceAutomationState.course_id == prompt.course_id,
            )
        )
        state.count_at_last_no = count
        await session.commit()


# -- the count ------------------------------------------------------------------------------------


async def test_the_count_comes_from_finalized_sessions_only(api: Api) -> None:
    """A draft is not an absence. Only Finalize creates one (D3), so only it counts."""
    keys = await ids(api)
    await record_absence(api, keys, day=0)

    async with api.app.state.db.sessionmaker() as session:
        # A second session that has ended but NOT been finalized.
        attendance = await session.scalar(select(AttendanceSession))
        draft = AttendanceSession(
            university_id=attendance.university_id,
            course_id=keys["course"],
            section_ids=[keys["section"]],
            instructor_id=None,
            source=SessionSource.SCHEDULE,
            session_date=(DAY + timedelta(days=1)).date(),
            start_time=DAY + timedelta(days=1),
            end_time=DAY + timedelta(days=1, hours=1),
            status=AttendanceSessionStatus.ENDED,
            started_by="USR-I1",
        )
        session.add(draft)
        await session.flush()
        session.add(
            Attendance(
                session_id=draft.id,
                student_id=keys["student"],
                section_id=keys["section"],
                timestamp=DAY,
                status=AttendanceStatus.ABSENT,
                confidence=None,
                marked_by="instructor:USR-I1",
            )
        )
        await session.commit()

        count = await absence_automation.final_absence_count(
            session,
            student_id=keys["student"],
            course_id=keys["course"],
            semester_id=keys["semester"],
        )
    assert count == 1


async def test_the_count_is_never_stored(api: Api) -> None:
    """Correcting a record has to change the count, so it is derived every time."""
    keys = await ids(api)
    for day in range(3):
        await record_absence(api, keys, day=day)
    await run(api, keys)

    async with api.app.state.db.sessionmaker() as session:
        state = await session.scalar(select(AbsenceAutomationState))
        # The state row records what has been DONE, never the tally.
        assert not hasattr(state, "absence_count")

        # An instructor corrects one of them to present.
        record = await session.scalar(select(Attendance).limit(1))
        record.status = AttendanceStatus.PRESENT
        await session.commit()
        recount = await absence_automation.final_absence_count(
            session,
            student_id=keys["student"],
            course_id=keys["course"],
            semester_id=keys["semester"],
        )
    assert recount == 2


# -- the warning letter ---------------------------------------------------------------------------


async def test_the_warning_fires_at_the_threshold_and_names_both_recipients(api: Api) -> None:
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=3, drop=6, re_ask=1)

    for day in range(2):
        await record_absence(api, keys, day=day)
        outcome = await run(api, keys)
        assert outcome.warning_sent is False

    await record_absence(api, keys, day=2)
    outcome = await run(api, keys)
    assert outcome.warning_sent is True
    assert outcome.count == 3

    logs = await notifications_of(api, NotificationType.ABSENCE_WARNING)
    # Student and instructor, each on both channels (spec §4.6).
    assert len(logs) == 4
    assert {row.recipient_type for row in logs} == {
        RecipientType.STUDENT,
        RecipientType.INSTRUCTOR,
    }
    assert {row.channel for row in logs} == {
        NotificationChannel.EMAIL,
        NotificationChannel.WHATSAPP,
    }
    assert all(row.status is NotificationStatus.PENDING for row in logs)


async def test_the_warning_never_fires_twice(api: Api) -> None:
    """Spec §4.6: exactly once ever for this student and course."""
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=2, drop=6, re_ask=1)
    for day in range(5):
        await record_absence(api, keys, day=day)
        await run(api, keys)

    logs = await notifications_of(api, NotificationType.ABSENCE_WARNING)
    assert len(logs) == 4  # the one occurrence, two recipients, two channels

    async with api.app.state.db.sessionmaker() as session:
        state = await session.scalar(select(AbsenceAutomationState))
    assert state.warning_sent_at is not None


async def test_a_lowered_threshold_still_warns_a_student_already_past_it(api: Api) -> None:
    """`>=` rather than `==`: a director lowering the threshold mid-semester must not create a
    student who silently skipped their warning."""
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=10, drop=12, re_ask=1)
    for day in range(4):
        await record_absence(api, keys, day=day)
        assert (await run(api, keys)).warning_sent is False

    async with api.app.state.db.sessionmaker() as session:
        config = await session.scalar(select(AbsenceAutomationConfig))
        config.warning_threshold = 3
        await session.commit()

    await record_absence(api, keys, day=4)
    assert (await run(api, keys)).warning_sent is True


async def test_the_instructor_hears_about_every_student_not_just_the_first(api: Api) -> None:
    """The instructor's copy is about one student, so it must not be deduped per course."""
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=1, drop=50, re_ask=1)

    async with api.app.state.db.sessionmaker() as session:
        others = list(
            await session.scalars(
                select(Student).where(Student.student_number.in_(["S001", "S002"]))
            )
        )
        assert len(others) == 2
        second = next(s for s in others if s.student_number == "S002")

    await record_absence(api, keys, day=0, students=[keys["student"], second.id])
    await run(api, keys)
    await run(api, {**keys, "student": second.id})

    logs = await notifications_of(api, NotificationType.ABSENCE_WARNING)
    to_instructor = [row for row in logs if row.recipient_type is RecipientType.INSTRUCTOR]
    # One per student, per channel — not one for the whole course.
    assert len(to_instructor) == 4
    assert len({row.related_student_id for row in to_instructor}) == 2


async def test_the_warning_text_is_the_specs_wording(api: Api) -> None:
    from app.core.notifications.templates import (
        absence_warning_instructor,
        absence_warning_student,
    )

    student = absence_warning_student(
        student_name="Sara", count=3, course_name="Data Structures", course_code="CSIS222"
    )
    assert student.body == (
        "Dear Sara, you have reached 3 absences in Data Structures (CSIS222). "
        "Continued absences may affect your standing in this course."
    )
    instructor = absence_warning_instructor(
        student_name="Sara",
        student_number="S001",
        count=3,
        course_name="Data Structures",
        course_code="CSIS222",
    )
    assert instructor.body == "Sara (S001) has reached 3 absences in Data Structures."


# -- the drop prompt ------------------------------------------------------------------------------


async def test_the_prompt_fires_at_the_drop_threshold(api: Api) -> None:
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=3, drop=6, re_ask=1)
    for day in range(5):
        await record_absence(api, keys, day=day)
        assert (await run(api, keys)).prompt_created is None

    await record_absence(api, keys, day=5)
    outcome = await run(api, keys)
    assert outcome.prompt_created is not None
    assert outcome.prompt_created.absence_count == 6
    assert outcome.prompt_created.status is DropPromptStatus.PENDING


async def test_the_prompt_is_never_emailed(api: Api) -> None:
    """Spec §4.6: the drop decision is an in-platform prompt, not a notice to read later.

    The warning letter at absence 1 *is* emailed, correctly. What must never appear is a
    notification carrying the drop question — and structurally there is no notification type
    that could.
    """
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=1, drop=2, re_ask=1)
    for day in range(2):
        await record_absence(api, keys, day=day)
        await run(api, keys)

    async with api.app.state.db.sessionmaker() as session:
        prompts = list(await session.scalars(select(DropDecisionPrompt)))
        notices = list(await session.scalars(select(NotificationLog)))
    assert len(prompts) == 1
    assert {row.type for row in notices} == {NotificationType.ABSENCE_WARNING}
    assert "Drop this student" not in str([row.dedupe_key for row in notices])
    assert not any("drop_prompt" in row.type.value for row in notices)


async def test_only_one_prompt_is_open_at_a_time(api: Api) -> None:
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=3, drop=3, re_ask=1)
    for day in range(6):
        await record_absence(api, keys, day=day)
        await run(api, keys)

    async with api.app.state.db.sessionmaker() as session:
        prompts = list(await session.scalars(select(DropDecisionPrompt)))
    assert len(prompts) == 1


async def test_after_a_no_the_prompt_returns_after_the_re_ask_interval(api: Api) -> None:
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=3, drop=3, re_ask=2)
    for day in range(3):
        await record_absence(api, keys, day=day)
        outcome = await run(api, keys)
    assert outcome.prompt_created is not None
    await answer_no(api, outcome.prompt_created.id, 3)

    # One more absence is not enough with re_ask_interval = 2.
    await record_absence(api, keys, day=3)
    assert (await run(api, keys)).prompt_created is None

    await record_absence(api, keys, day=4)
    again = await run(api, keys)
    assert again.prompt_created is not None
    assert again.prompt_created.absence_count == 5


async def test_a_dropped_student_stops_being_tracked(api: Api) -> None:
    """Spec §4.6 Yes, step 2: no further absences are processed for them."""
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=2, drop=3, re_ask=1)
    for day in range(3):
        await record_absence(api, keys, day=day)
        await run(api, keys)

    async with api.app.state.db.sessionmaker() as session:
        await absence_automation.mark_dropped_locally(
            session,
            student_id=keys["student"],
            course_id=keys["course"],
            semester_id=keys["semester"],
            section_id=keys["section"],
            now=DAY,
        )
        await session.commit()

    before = len(await notifications_of(api, NotificationType.ABSENCE_WARNING))
    for day in range(3, 8):
        await record_absence(api, keys, day=day)
        outcome = await run(api, keys)
        assert outcome.prompt_created is None
    assert len(await notifications_of(api, NotificationType.ABSENCE_WARNING)) == before


def test_should_prompt_refuses_a_dropped_student_on_its_own(api: Api) -> None:
    """`run_for_absence` returns early for a dropped student, so this predicate is also checked
    directly — otherwise the outer guard hides whether the rule itself is right."""
    state = AbsenceAutomationState(
        student_id=uuid.uuid4(),
        course_id=uuid.uuid4(),
        semester_id=uuid.uuid4(),
        section_id=uuid.uuid4(),
        dropped_at=DAY,
    )
    thresholds = absence_automation.Thresholds(warning=3, drop=6, re_ask=1)
    assert absence_automation.should_prompt(99, thresholds, state, has_open_prompt=False) is False

    state.dropped_at = None
    assert absence_automation.should_prompt(99, thresholds, state, has_open_prompt=False) is True


def test_should_warn_refuses_once_the_warning_has_gone_out(api: Api) -> None:
    state = AbsenceAutomationState(
        student_id=uuid.uuid4(),
        course_id=uuid.uuid4(),
        semester_id=uuid.uuid4(),
        section_id=uuid.uuid4(),
    )
    thresholds = absence_automation.Thresholds(warning=3, drop=6, re_ask=1)
    assert absence_automation.should_warn(3, thresholds, state) is True
    state.warning_sent_at = DAY
    assert absence_automation.should_warn(99, thresholds, state) is False


# -- the spec's worked example --------------------------------------------------------------------


async def test_the_specs_worked_example(api: Api) -> None:
    """Spec §4.6, verbatim: warning=3, drop=6, re_ask=1.

    Absence 3 -> warning to the student and the instructor.
    Absence 6 -> prompt.
    "No"      -> reminder, then another prompt at absence 7.
    """
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=3, drop=6, re_ask=1)

    warned_at = None
    prompted_at = []
    for day in range(6):
        await record_absence(api, keys, day=day)
        outcome = await run(api, keys)
        if outcome.warning_sent:
            warned_at = outcome.count
        if outcome.prompt_created is not None:
            prompted_at.append(outcome.count)

    assert warned_at == 3, "the warning fires on the third absence"
    assert prompted_at == [6], "the prompt fires on the sixth, and only then"

    # Dr. Ahmad answers No on absence 6.
    async with api.app.state.db.sessionmaker() as session:
        prompt = await session.scalar(select(DropDecisionPrompt))
    await answer_no(api, prompt.id, 6)

    # Sara records her 7th absence: the very next one, because re_ask_interval = 1.
    await record_absence(api, keys, day=6)
    seventh = await run(api, keys)
    assert seventh.count == 7
    assert seventh.prompt_created is not None
    assert seventh.prompt_created.absence_count == 7
    assert seventh.warning_sent is False, "the warning is once ever, not once per prompt"


# -- running from a real finalized session --------------------------------------------------------


async def test_run_for_session_processes_every_absence_it_created(api: Api) -> None:
    keys = await ids(api)
    await set_thresholds(api, keys["course"], warning=1, drop=50, re_ask=1)
    await record_absence(api, keys, day=0)

    async with api.app.state.db.sessionmaker() as session:
        attendance = await session.scalar(select(AttendanceSession))
        outcomes = await absence_automation.run_for_session(session, attendance, now=DAY)
        await session.commit()

    assert len(outcomes) == 1
    assert outcomes[0].count == 1
    assert outcomes[0].warning_sent is True
