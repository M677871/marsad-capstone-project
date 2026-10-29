"""Characterization tests for refactor item R2: splitting proctoring's `service.py`.

Written before the split and passing against the old, single-module code; they then run
unmodified against the split. They pin what the split could break without any existing test
noticing:

* every name callers reach through `exam_service` (the app imports
  `app.features.proctoring.service`; the tests use the `app.services.exam_service` alias) is still
  there, as the very same object;
* patching `app.services.exam_service.verify_password`, as `test_security.py` does, still reaches
  the code that checks pairing codes. That test cannot tell on its own: its assertion also holds
  when the patch misses;
* the pairing-code format, the log line that settling a register writes (and its logger), the
  types the lifecycle returns, and listing and reviewing an event.
"""

import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import ProctoringEventType, ProctoringReviewStatus
from app.features.proctoring.services import exam_service
from app.features.proctoring.services import exam_service as feature_service
from app.models import Course, CourseSection, ExamSession, ProctoringEvent
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_sis import FakeSIS

EXAM_TIME = datetime(2026, 9, 21, 9, 0, tzinfo=UTC)

#: Every name the application and the tests use through `exam_service`, plus its public types and
#: constants.
CALLER_NAMES = [
    "active_exams_for",
    "camera_tokens_for",
    "can_manage",
    "close_grace_window",
    "courses_in",
    "end_exam",
    "ended_exams_awaiting_review",
    "events_for",
    "exam_roster",
    "grace_closes_at",
    "instructor_for_section",
    "issue_camera_code",
    "load_for",
    "pre_attendance_counts",
    "record_recognition",
    "redeem_camera_code",
    "review_event",
    "start_exam",
    "CODE_ALPHABET",
    "CODE_LENGTH",
    "GraceResult",
    "RosterEntry",
]


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=EXAM_TIME):
        await context.onboard()
        yield context


async def _start_exam(api: Api) -> uuid.UUID:
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        sections = list(
            await session.scalars(
                select(CourseSection.id).where(CourseSection.course_id == course.id)
            )
        )
    response = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(sid) for sid in sections],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["exam"]["id"])


async def _issue_code(api: Api, exam_id: uuid.UUID) -> str:
    response = await api.client.post(
        f"/api/exams/{exam_id}/camera-codes",
        json={"label": "Back of hall"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 201, response.text
    code: str = response.json()["code"]
    return code


@pytest.mark.parametrize("name", CALLER_NAMES)
def test_every_name_callers_use_is_on_the_service(name: str) -> None:
    assert getattr(exam_service, name) is getattr(feature_service, name)


async def test_patching_verify_password_through_the_old_path_reaches_pairing(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = await _issue_code(api, await _start_exam(api))
    checked: list[str] = []

    def refuse_everything(password: str, password_hash: str) -> bool:
        checked.append(password)
        return False

    monkeypatch.setattr(
        "app.features.proctoring.services.exam_service.verify_password", refuse_everything
    )
    response = await api.client.post("/api/exams/pair", json={"code": code})
    # With the real check this very code pairs; only the patched one can refuse it.
    assert response.status_code == 401
    assert checked == [code]


async def test_a_pairing_code_is_eight_unambiguous_characters(api: Api) -> None:
    code = await _issue_code(api, await _start_exam(api))
    assert exam_service.CODE_LENGTH == 8
    assert len(code) == exam_service.CODE_LENGTH
    assert set(code) <= set(exam_service.CODE_ALPHABET)
    assert not set(code) & set("IO01")


async def test_settling_the_register_is_logged_on_the_exams_logger(
    api: Api, caplog: pytest.LogCaptureFixture
) -> None:
    exam_id = await _start_exam(api)
    caplog.set_level(logging.INFO, logger="app.exams")
    response = await api.client.post(
        f"/api/exams/{exam_id}/close-grace", headers=bearer(api.sis.instructor_token("I1"))
    )
    assert response.status_code == 200, response.text
    settled = [
        record
        for record in caplog.records
        if record.name == "app.exams" and "pre-attendance closed" in record.getMessage()
    ]
    assert len(settled) == 1
    assert settled[0].getMessage().startswith(f"exam {exam_id} pre-attendance closed: 0 present, ")


async def test_the_roster_and_the_settled_register_are_the_services_own_types(api: Api) -> None:
    exam_id = await _start_exam(api)
    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
        roster = await exam_service.exam_roster(session, exam)
        assert roster
        assert all(isinstance(entry, exam_service.RosterEntry) for entry in roster)
        result = await exam_service.close_grace_window(
            session, exam, now=EXAM_TIME + timedelta(minutes=20)
        )
        assert isinstance(result, exam_service.GraceResult)
        assert result.present == []
        assert sorted(row.student_id for row in result.absent) == sorted(
            entry.student_id for entry in roster
        )
        await session.rollback()


async def test_an_event_is_listed_and_reviewed_through_the_service(api: Api) -> None:
    exam_id = await _start_exam(api)
    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
        event = ProctoringEvent(
            exam_session_id=exam.id,
            student_id=None,
            camera_id="user:I1",
            event_type=ProctoringEventType.PHONE_DETECTED,
            confidence=0.91,
            timestamp=EXAM_TIME,
        )
        session.add(event)
        await session.commit()
        listed = await exam_service.events_for(session, exam, unreviewed_only=True)
        assert [(row.id, name) for row, name in listed] == [(event.id, None)]

    response = await api.client.patch(
        f"/api/exams/{exam_id}/events/{event.id}",
        json={"review_status": "dismissed"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    async with api.app.state.db.sessionmaker() as session:
        reviewed = await session.get(ProctoringEvent, event.id)
        assert reviewed.review_status is ProctoringReviewStatus.DISMISSED
        assert reviewed.reviewed_by is not None
        assert reviewed.reviewed_at == EXAM_TIME
        exam = await session.get(ExamSession, exam_id)
        assert await exam_service.events_for(session, exam, unreviewed_only=True) == []
