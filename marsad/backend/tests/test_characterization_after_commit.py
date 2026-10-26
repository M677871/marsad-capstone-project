"""Characterization tests for the after-commit delivery step (refactor Step 4c, R1).

Written against the code as it stood before Step 4c, where five places each wrote out "commit,
then deliver what was queued" by hand, and run unmodified against the code after it. At each of
the five places they pin:

* delivery starts only after the commit: when it starts, the notices' own `pending` rows, written
  in the same transaction as the decision, are already visible to another session;
* nothing is delivered and nothing is published when that commit fails;
* a delivery step that crashes does not undo the commit;
* channel errors are logged and swallowed as they are today: each row ends `failed` with its
  reason, the log line names only the kind of failure, and nothing reaches the caller;
* the notices go out in the same order, and in the same order relative to the live events: a
  request publishes first and delivers after its response, the ticker delivers first.

The five places: Finalize, a drop decision, "Settle the register now", "End exam", and the ticker
settling an exam whose grace window has run out. A Yes the SIS refuses is pinned as well: it
commits the refusal itself, and must deliver and publish nothing.
"""

import logging
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import NotificationStatus
from app.core.notifications import outbox
from app.core.notifications.channels import DeliveryError, NotConfiguredError
from app.core.notifications.templates import Message
from app.core.realtime.hub import Event
from app.features.proctoring import service as exam_service
from app.features.proctoring.jobs import close_due_grace_windows
from app.models import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    AttendanceSession,
    Course,
    CourseSection,
    DropDecisionPrompt,
    ExamSession,
    NotificationLog,
    Student,
)
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_sis import FakeSIS


def expect(key: str, value: object) -> None:
    """Compares with what the code did before Step 4c: PINNED, at the end of this file."""
    assert value == PINNED[key], key


# The fake SIS timetable has CSIS222 A and B together on Monday 08:00-09:30, Beirut.
DURING_CLASS = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)
EXAM_TIME = datetime(2026, 9, 21, 9, 0, tzinfo=UTC)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@asynccontextmanager
async def running(now: datetime, fake_sis: FakeSIS) -> AsyncIterator[Api]:
    """The application with a frozen clock and an onboarded university, torn down as the
    `api` fixtures tear it down."""
    contexts = build_api(make_settings(), fake_sis, now=now)
    api = await anext(contexts)
    try:
        await api.onboard()
        yield api
    finally:
        await anext(contexts, None)


def instructor(api: Api) -> dict[str, str]:
    return bearer(api.sis.instructor_token("I1"))


# -- what is observed -----------------------------------------------------------------------------


@dataclass
class Observed:
    timeline: list[str] = field(default_factory=list)
    queued: list[uuid.UUID] = field(default_factory=list)
    delivered: list[uuid.UUID] = field(default_factory=list)


# Which absent student comes first depends on the order the database returns them in, the same
# before and after Step 4c; what is pinned is that delivery follows the queue, whatever it holds.
STUDENT = re.compile(r"\bst\d+@|\bStudent \d+")


def any_student(lines: list[str]) -> list[str]:
    return [
        STUDENT.sub(lambda m: "st<n>@" if m.group().startswith("st") else "Student <n>", line)
        for line in lines
    ]


# Each send has the next outcome in this cycle, so every branch of the delivery step is taken.
OUTCOMES: list[Callable[[], Exception] | None] = [
    None,
    lambda: NotConfiguredError("not set up: a required setting is missing"),
    lambda: DeliveryError("the provider refused the message"),
    lambda: RuntimeError("a bug inside the channel"),
]


class FakeChannels:
    """Stands in for `app.state.channels`: records every send and fails them in a fixed cycle."""

    def __init__(self, observed: Observed) -> None:
        self.observed = observed
        self.sends = 0

    def by_name(self, name: str) -> "FakeChannel":
        return FakeChannel(name, self)


class FakeChannel:
    def __init__(self, name: str, owner: FakeChannels) -> None:
        self.name = name
        self.owner = owner

    async def send(self, *, to: str, message: Message) -> None:
        make_error = OUTCOMES[self.owner.sends % len(OUTCOMES)]
        self.owner.sends += 1
        error = make_error() if make_error else None
        result = type(error).__name__ if error else "sent"
        self.owner.observed.timeline.append(
            f"send {self.name} to {to or '-'}: {message.subject} -> {result}"
        )
        if error is not None:
            raise error


def observe(api: Api, monkeypatch: pytest.MonkeyPatch) -> Observed:
    """Records, in order, every live event published, the start of each delivery step (with
    whether its rows were already committed), and every send; and the order notices were queued
    in and handed to delivery in."""
    observed = Observed()
    queue = outbox.queue

    async def recording_queue(session: AsyncSession, **kwargs: Any) -> Any:
        created = await queue(session, **kwargs)
        observed.queued += [item.log_id for item in created]
        return created

    monkeypatch.setattr(outbox, "queue", recording_queue)
    hub = api.app.state.event_hub
    publish = hub.publish

    def recording_publish(event: Event) -> Any:
        observed.timeline.append(f"publish {event.type}")
        return publish(event)

    monkeypatch.setattr(hub, "publish", recording_publish)
    deliver = outbox.deliver

    async def recording_deliver(
        sessionmaker: Any, channels: Any, queued: Any, **kwargs: Any
    ) -> Any:
        ids = [item.log_id for item in queued]
        observed.delivered += ids
        async with sessionmaker() as session:
            rows = list(
                await session.scalars(select(NotificationLog).where(NotificationLog.id.in_(ids)))
            )
        committed = len(rows) == len(ids) and all(
            row.status is NotificationStatus.PENDING for row in rows
        )
        observed.timeline.append(
            f"deliver {len(ids)} notices; their rows already committed and pending: {committed}"
        )
        return await deliver(sessionmaker, channels, queued, **kwargs)

    monkeypatch.setattr(outbox, "deliver", recording_deliver)
    api.app.state.channels = FakeChannels(observed)
    return observed


def refuse_the_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    """The commit that carries queued notices fails, as a lost connection would make it fail.

    A session that queued notices is marked as it queues them (its flushed rows cannot be
    found again: the identity map holds them only weakly). Any other commit goes through.
    """
    queue = outbox.queue
    commit = AsyncSession.commit

    async def marking_queue(session: AsyncSession, **kwargs: Any) -> Any:
        created = await queue(session, **kwargs)
        session.info["queued notices"] = True
        return created

    async def refusing_commit(self: AsyncSession) -> None:
        if self.info.get("queued notices"):
            raise RuntimeError("the commit was refused")
        await commit(self)

    monkeypatch.setattr(outbox, "queue", marking_queue)
    monkeypatch.setattr(AsyncSession, "commit", refusing_commit)


async def rows_of(api: Api, ids: list[uuid.UUID]) -> list[str]:
    """Each delivered notice as it ended up on its log row, in delivery order."""
    async with api.app.state.db.sessionmaker() as session:
        rows = {
            row.id: row
            for row in await session.scalars(
                select(NotificationLog).where(NotificationLog.id.in_(ids))
            )
        }
    return [
        f"{rows[i].type.value} {rows[i].recipient_type.value} {rows[i].channel.value}: "
        f"{rows[i].status.value}" + (f" ({rows[i].error})" if rows[i].error else "")
        for i in ids
    ]


async def notification_count(api: Api) -> int:
    async with api.app.state.db.sessionmaker() as session:
        return len(list(await session.scalars(select(NotificationLog.id))))


def delivery_log(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        f"{record.levelname} {UUID.sub('<id>', record.getMessage())}"
        for record in caplog.records
        if record.name == "app.notifications"
    ]


# -- the five places, each prepared to queue notices and raise drop prompts -----------------------


async def low_thresholds(api: Api) -> None:
    """A warning and a drop prompt at the first absence, so an absence also queues a warning
    letter and raises a prompt."""
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        assert course is not None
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


async def class_in_progress(api: Api) -> uuid.UUID:
    await low_thresholds(api)
    current = await api.client.get("/api/attendance/current", headers=instructor(api))
    assert current.status_code == 200, current.text
    started = await api.client.post(
        "/api/attendance/sessions",
        json={"session_key": current.json()["session"]["key"]},
        headers=instructor(api),
    )
    assert started.status_code == 201, started.text
    return uuid.UUID(started.json()["session"]["id"])


async def exam_in_pre_attendance(api: Api) -> uuid.UUID:
    """A CSIS222 exam in its grace window, in which S001 has already been recognised."""
    await low_thresholds(api)
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        assert course is not None
        sections = list(
            await session.scalars(
                select(CourseSection.id)
                .where(CourseSection.course_id == course.id)
                .order_by(CourseSection.section_name)
            )
        )
    started = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(section) for section in sections],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
        headers=instructor(api),
    )
    assert started.status_code == 201, started.text
    exam_id = uuid.UUID(started.json()["exam"]["id"])
    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        assert exam is not None
        assert student is not None
        await exam_service.record_recognition(
            session, exam, student_id=student.id, confidence=0.9, now=EXAM_TIME
        )
        await session.commit()
    return exam_id


async def pending_prompt(api: Api) -> uuid.UUID:
    """A pending drop prompt for S001 in CSIS222-A, as the state machine leaves one."""
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        assert course is not None
        section = await session.scalar(
            select(CourseSection).where(
                CourseSection.course_id == course.id, CourseSection.section_name == "A"
            )
        )
        student = await session.scalar(select(Student).where(Student.student_number == "S001"))
        assert section is not None
        assert student is not None
        prompt = DropDecisionPrompt(
            student_id=student.id,
            course_id=course.id,
            section_id=section.id,
            semester_id=section.semester_id,
            absence_count=6,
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
        return prompt.id


async def finalize(api: Api, session_id: uuid.UUID) -> None:
    response = await api.client.post(
        f"/api/attendance/sessions/{session_id}/finalize", headers=instructor(api)
    )
    assert response.status_code == 200, response.text


async def answer_no(api: Api, prompt_id: uuid.UUID) -> None:
    response = await api.client.post(
        f"/api/drop-prompts/{prompt_id}/decision",
        json={"decision": "no", "reason": "a medical certificate is on its way"},
        headers=instructor(api),
    )
    assert response.status_code == 200, response.text


async def settle_now(api: Api, exam_id: uuid.UUID) -> None:
    response = await api.client.post(f"/api/exams/{exam_id}/close-grace", headers=instructor(api))
    assert response.status_code == 200, response.text


async def end_exam(api: Api, exam_id: uuid.UUID) -> None:
    response = await api.client.post(f"/api/exams/{exam_id}/end", headers=instructor(api))
    assert response.status_code == 200, response.text


async def tick(api: Api, exam_id: uuid.UUID) -> None:
    async with api.app.state.db.sessionmaker() as session:
        await close_due_grace_windows(
            session,
            hub=api.app.state.event_hub,
            channels=api.app.state.channels,
            sessionmaker=api.app.state.db.sessionmaker,
            now=EXAM_TIME + timedelta(minutes=20),
        )


async def attendance_state(api: Api, session_id: uuid.UUID) -> str:
    async with api.app.state.db.sessionmaker() as session:
        row = await session.get(AttendanceSession, session_id)
        assert row is not None
        return row.status.value


async def prompt_state(api: Api, prompt_id: uuid.UUID) -> str:
    async with api.app.state.db.sessionmaker() as session:
        row = await session.get(DropDecisionPrompt, prompt_id)
        assert row is not None
        return row.status.value


async def exam_state(api: Api, exam_id: uuid.UUID) -> str:
    async with api.app.state.db.sessionmaker() as session:
        row = await session.get(ExamSession, exam_id)
        assert row is not None
        return row.status.value


@dataclass(frozen=True)
class Site:
    name: str
    now: datetime
    prepare: Callable[[Api], Awaitable[uuid.UUID]]
    act: Callable[[Api, uuid.UUID], Awaitable[None]]
    state: Callable[[Api, uuid.UUID], Awaitable[str]]


SITES = [
    Site("finalize", DURING_CLASS, class_in_progress, finalize, attendance_state),
    Site("drop-decision-no", EXAM_TIME, pending_prompt, answer_no, prompt_state),
    Site("settle-now", EXAM_TIME, exam_in_pre_attendance, settle_now, exam_state),
    Site("end-exam", EXAM_TIME, exam_in_pre_attendance, end_exam, exam_state),
    Site("ticker", EXAM_TIME, exam_in_pre_attendance, tick, exam_state),
]


# -- the pinned behaviour -------------------------------------------------------------------------


@pytest.mark.parametrize("site", SITES, ids=lambda site: site.name)
async def test_delivery_follows_the_commit_in_order_and_swallows_channel_errors(
    site: Site,
    fake_sis: FakeSIS,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async with running(site.now, fake_sis) as api:
        target = await site.prepare(api)
        observed = observe(api, monkeypatch)
        caplog.set_level(logging.INFO, logger="app.notifications")
        caplog.clear()

        await site.act(api, target)

        # Every notice queued is handed to delivery once, in the order it was queued; the rows
        # below follow that order, one send each.
        assert observed.queued
        assert observed.delivered == observed.queued
        expect(f"{site.name}: timeline", any_student(observed.timeline))
        expect(f"{site.name}: delivery log", delivery_log(caplog))
        expect(f"{site.name}: rows", await rows_of(api, observed.delivered))
        expect(f"{site.name}: state", await site.state(api, target))


@pytest.mark.parametrize("site", SITES, ids=lambda site: site.name)
async def test_nothing_is_delivered_or_published_when_the_commit_fails(
    site: Site, fake_sis: FakeSIS, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with running(site.now, fake_sis) as api:
        target = await site.prepare(api)
        before = await notification_count(api)
        observed = observe(api, monkeypatch)
        refuse_the_commit(monkeypatch)

        with pytest.raises(RuntimeError, match="the commit was refused"):
            await site.act(api, target)
        monkeypatch.undo()

        assert observed.timeline == []
        assert await notification_count(api) == before
        expect(f"{site.name}: state after a failed commit", await site.state(api, target))


@pytest.mark.parametrize("site", SITES, ids=lambda site: site.name)
async def test_a_delivery_step_that_crashes_does_not_undo_the_commit(
    site: Site, fake_sis: FakeSIS, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with running(site.now, fake_sis) as api:
        target = await site.prepare(api)
        handed_over: list[uuid.UUID] = []

        async def crashing_deliver(
            sessionmaker: Any, channels: Any, queued: Any, **kwargs: Any
        ) -> Any:
            handed_over.extend(item.log_id for item in queued)
            raise RuntimeError("the delivery step crashed")

        monkeypatch.setattr(outbox, "deliver", crashing_deliver)

        with pytest.raises(RuntimeError, match="the delivery step crashed"):
            await site.act(api, target)
        monkeypatch.undo()

        # The decision stands, and so do its notices: still `pending`, never claimed as sent.
        expect(f"{site.name}: state after a crashed delivery", await site.state(api, target))
        assert handed_over
        assert all(row.endswith(": pending") for row in await rows_of(api, handed_over))


async def test_a_yes_the_sis_refuses_delivers_and_publishes_nothing(
    fake_sis: FakeSIS, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with running(EXAM_TIME, fake_sis) as api:
        prompt_id = await pending_prompt(api)
        # Verify a token once first, so the SIS public key is cached: this is about the drop.
        await api.client.get("/api/me", headers=instructor(api))
        observed = observe(api, monkeypatch)
        api.sis.down = True

        response = await api.client.post(
            f"/api/drop-prompts/{prompt_id}/decision",
            json={"decision": "yes"},
            headers=instructor(api),
        )

        assert response.status_code == 502
        assert observed.timeline == []
        expect("drop-decision-yes-refused: state", await prompt_state(api, prompt_id))


async def test_a_yes_the_sis_accepts_publishes_after_the_commit(
    fake_sis: FakeSIS, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with running(EXAM_TIME, fake_sis) as api:
        prompt_id = await pending_prompt(api)
        observed = observe(api, monkeypatch)

        response = await api.client.post(
            f"/api/drop-prompts/{prompt_id}/decision",
            json={"decision": "yes"},
            headers=instructor(api),
        )

        assert response.status_code == 200, response.text
        expect("drop-decision-yes: timeline", observed.timeline)
        expect("drop-decision-yes: state", await prompt_state(api, prompt_id))


# What the code before Step 4c did, recorded by running these same tests against it.
PINNED: dict[str, Any] = {
    "finalize: timeline": [
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish attendance.session_state",
        "deliver 16 notices; their rows already committed and pending: True",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
    ],
    "finalize: delivery log": [
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
    ],
    "finalize: rows": [
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
    ],
    "finalize: state": "finalized",
    "drop-decision-no: timeline": [
        "publish drop_prompt.decided",
        "deliver 2 notices; their rows already committed and pending: True",
        "send email to st<n>@u1.example: Attendance reminder -> sent",
        "send whatsapp to -: Attendance reminder -> NotConfiguredError",
    ],
    "drop-decision-no: delivery log": [
        "WARNING notification <id> not sent: not set up: a required setting is missing"
    ],
    "drop-decision-no: rows": [
        "drop_reminder student email: sent",
        "drop_reminder student whatsapp: failed (not set up: a required setting is missing)",
    ],
    "drop-decision-no: state": "no",
    "settle-now: timeline": [
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish exam.state",
        "deliver 24 notices; their rows already committed and pending: True",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
    ],
    "settle-now: delivery log": [
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
    ],
    "settle-now: rows": [
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
    ],
    "settle-now: state": "monitoring",
    "end-exam: timeline": [
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish exam.state",
        "deliver 24 notices; their rows already committed and pending: True",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
    ],
    "end-exam: delivery log": [
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
    ],
    "end-exam: rows": [
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
    ],
    "end-exam: state": "ended",
    "ticker: timeline": [
        "deliver 24 notices; their rows already committed and pending: True",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Exam absence — DS -> sent",
        "send whatsapp to -: Exam absence — DS -> NotConfiguredError",
        "send email to i1@u1.example: Exam absence — Student <n>, DS -> DeliveryError",
        "send whatsapp to +96170000001: Exam absence — Student <n>, DS -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "send email to st<n>@u1.example: Attendance warning — CSIS222 -> sent",
        "send whatsapp to -: Attendance warning — CSIS222 -> NotConfiguredError",
        "send email to i1@u1.example: Attendance warning — Student <n>, CSIS222 -> DeliveryError",
        "send whatsapp to +96170000001: Attendance warning — Student <n>, CSIS222 -> RuntimeError",
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish drop_prompt.created",
        "publish exam.state",
    ],
    "ticker: delivery log": [
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
        "WARNING notification <id> not sent: not set up: a required setting is missing",
        "WARNING notification <id> failed on email; the reason is recorded on its log row",
        "ERROR notification <id> raised RuntimeError unexpectedly; the details are on its log row",
    ],
    "ticker: rows": [
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug inside "
        "the channel)",
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug inside "
        "the channel)",
        "exam_absence student email: sent",
        "exam_absence student whatsapp: failed (not set up: a required setting is missing)",
        "exam_absence instructor email: failed (the provider refused the message)",
        "exam_absence instructor whatsapp: failed (unexpected RuntimeError: a bug inside "
        "the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
        "absence_warning student email: sent",
        "absence_warning student whatsapp: failed (not set up: a required setting is missing)",
        "absence_warning instructor email: failed (the provider refused the message)",
        "absence_warning instructor whatsapp: failed (unexpected RuntimeError: a bug "
        "inside the channel)",
    ],
    "ticker: state": "monitoring",
    "finalize: state after a failed commit": "active",
    "drop-decision-no: state after a failed commit": "pending",
    "settle-now: state after a failed commit": "pre_attendance",
    "end-exam: state after a failed commit": "pre_attendance",
    "ticker: state after a failed commit": "pre_attendance",
    "finalize: state after a crashed delivery": "finalized",
    "drop-decision-no: state after a crashed delivery": "no",
    "settle-now: state after a crashed delivery": "monitoring",
    "end-exam: state after a crashed delivery": "ended",
    "ticker: state after a crashed delivery": "monitoring",
    "drop-decision-yes-refused: state": "sis_failed",
    "drop-decision-yes: timeline": ["publish drop_prompt.decided"],
    "drop-decision-yes: state": "yes",
}
