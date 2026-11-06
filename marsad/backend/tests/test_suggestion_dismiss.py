"""A dismissed suggestion stays dismissed for the session (SUGGESTION_DISMISS_FOR_SESSION).

A picture on the wall that scores in the review band (or below the auto-mark level) is suggested on
every frame. "Dismiss" used to take it off the list until the next frame. With the switch on it
holds for the session; a face at or above the auto-mark level is still marked, and the instructor
can still mark the student by hand. Real `mrsad_test` database; synthetic vectors.
"""

import math
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.live_session_registry import LiveSession
from app.models import AttendanceSession, FaceEmbedding, Student
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import STUB_MODEL_VERSION, StubInferencePool
from tests.fake_sis import FakeSIS
from tests.test_api_attendance import DURING_CLASS, open_live, start

DIMENSIONS = 512


def axis(index: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[index] = 1.0
    return vector


def face(*parts: tuple[int, float]) -> list[float]:
    vector = [0.0] * DIMENSIONS
    for index, value in parts:
        vector[index] = value
    vector[99] = math.sqrt(max(0.0, 1.0 - sum(value * value for _, value in parts)))
    return vector


PHOTOS = [axis(6), axis(7), axis(8)]
PICTURE = face((6, 0.54), (7, 0.54), (8, 0.54))  # accepted at 0.47, below a level of 0.62
THEMSELF = axis(6)


@pytest.fixture
async def taking(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def enroll(api: Api, number: str) -> uuid.UUID:
    async with api.app.state.db.sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.student_number == number))
        assert student is not None
        for photo in PHOTOS:
            session.add(
                FaceEmbedding(
                    student_id=student.id, embedding=photo, model_version=STUB_MODEL_VERSION
                )
            )
        await session.commit()
        return student.id


async def begin(api: Api) -> tuple[uuid.UUID, LiveSession]:
    session_id = uuid.UUID((await start(api))["session"]["id"])
    await open_live(api, session_id)
    live = api.app.state.live_sessions.get(session_id)
    assert live is not None
    return session_id, live


async def frames(
    api: Api, session_id: uuid.UUID, live: LiveSession, probe: list[float], *, at: int, count: int
) -> list[live_attendance.FrameResult]:
    results = []
    async with api.app.state.db.sessionmaker() as session:
        attendance = await session.get(AttendanceSession, session_id)
        assert attendance is not None
        for index in range(count):
            results.append(
                await live_attendance.process_frame(
                    session,
                    attendance=attendance,
                    live=live,
                    embeddings=[tuple(probe)],
                    settings=api.settings,
                    model_version=STUB_MODEL_VERSION,
                    hub=api.app.state.event_hub,
                    now=DURING_CLASS + timedelta(seconds=at + index),
                )
            )
    return results


async def dismiss(api: Api, session_id: uuid.UUID, student: uuid.UUID) -> dict:
    response = await api.client.post(
        f"/api/attendance/sessions/{session_id}/suggestions/{student}",
        json={"decision": "reject"},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_the_switch_is_on_by_default() -> None:
    assert Settings.model_fields["suggestion_dismiss_for_session"].default is True


async def test_on_a_dismissed_picture_is_not_suggested_again(taking: Api) -> None:
    student = await enroll(taking, "S001")
    taking.settings.match_auto_mark_level = 0.62
    taking.settings.suggestion_dismiss_for_session = True
    session_id, live = await begin(taking)
    before = await frames(taking, session_id, live, PICTURE, at=0, count=3)
    assert all(r.suggested == [student] for r in before)
    view = await dismiss(taking, session_id, student)
    assert view["suggestions"] == []
    after = await frames(taking, session_id, live, PICTURE, at=3, count=6)
    assert all(r.suggested == [] and r.marked == [] for r in after)
    assert live.suggestions == {}


async def test_off_a_dismissed_picture_comes_back_on_the_next_frame(taking: Api) -> None:
    student = await enroll(taking, "S001")
    taking.settings.match_auto_mark_level = 0.62
    taking.settings.suggestion_dismiss_for_session = False
    session_id, live = await begin(taking)
    await frames(taking, session_id, live, PICTURE, at=0, count=2)
    await dismiss(taking, session_id, student)
    after = await frames(taking, session_id, live, PICTURE, at=2, count=2)
    assert all(r.suggested == [student] for r in after)
    assert student in live.suggestions


async def test_on_a_dismissed_student_who_really_arrives_is_still_marked(taking: Api) -> None:
    student = await enroll(taking, "S001")
    taking.settings.match_auto_mark_level = 0.62
    taking.settings.suggestion_dismiss_for_session = True
    session_id, live = await begin(taking)
    await frames(taking, session_id, live, PICTURE, at=0, count=2)
    await dismiss(taking, session_id, student)
    results = await frames(taking, session_id, live, THEMSELF, at=2, count=3)
    assert [r.marked for r in results] == [[], [], [student]]


async def test_confirming_a_suggestion_still_marks_present(taking: Api) -> None:
    student = await enroll(taking, "S001")
    taking.settings.match_auto_mark_level = 0.62
    session_id, live = await begin(taking)
    await frames(taking, session_id, live, PICTURE, at=0, count=2)
    response = await taking.client.post(
        f"/api/attendance/sessions/{session_id}/suggestions/{student}",
        json={"decision": "confirm"},
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    record = next(r for r in response.json()["records"] if r["student_id"] == str(student))
    assert record["status"] == "present"
    assert record["marked_by"].startswith("instructor:")
    assert student not in live.dismissed
