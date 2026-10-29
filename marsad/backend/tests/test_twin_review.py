"""Attendance with confirmed twins (TWIN_REVIEW_MARGIN, ARCHITECTURE.md §5.9).

Two students a director confirmed are different people, with faces 0.80 alike — the way the
stock model sees identical twins. When a frame's best two candidates are that pair and the face
leads by less than the margin, nobody is marked: the instructor gets a suggestion that names
both. Real `mrsad_test` database and the real frame pipeline; synthetic vectors.
"""

import math
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select

from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.live_session_registry import LiveSessionRegistry
from app.models import AttendanceSession, ConfirmedDistinctPair, FaceEmbedding, Student
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import STUB_MODEL_VERSION, StubInferencePool
from tests.fake_sis import FakeSIS
from tests.test_api_attendance import DURING_CLASS, open_live, start

DIMENSIONS = 512
TWINS = 0.80


def plane(cos_a: float, sin_a: float) -> list[float]:
    """A unit vector in the plane of axes 6 and 12."""
    vector = [0.0] * DIMENSIONS
    vector[6], vector[12] = cos_a, sin_a
    return vector


#: Twin A's face is axis 6; twin B's is at 0.80 to it, in the same plane.
TWIN_A = plane(1.0, 0.0)
TWIN_B = plane(TWINS, math.sqrt(1 - TWINS**2))


def face_leading_a_by(gap: float) -> tuple[list[float], float, float]:
    """A face in the twins' plane, closer to A than to B by exactly `gap`; with both scores."""
    sine_b = math.sqrt(1 - TWINS**2)
    low, high = 0.0, math.pi / 2
    for _ in range(60):  # bisect: A's lead shrinks as the face turns towards B
        middle = (low + high) / 2
        lead = math.cos(middle) - (TWINS * math.cos(middle) + sine_b * math.sin(middle))
        if lead > gap:
            low = middle
        else:
            high = middle
    angle = (low + high) / 2
    face = plane(math.cos(angle), math.sin(angle))
    return face, math.cos(angle), TWINS * math.cos(angle) + sine_b * math.sin(angle)


@pytest.fixture
async def taking(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def twins(api: Api, *, confirmed: bool) -> tuple[uuid.UUID, uuid.UUID]:
    """S001 and S002, both on the roster, enrolled as twins; confirmed distinct or not."""
    async with api.app.state.db.sessionmaker() as session:
        students = {
            s.student_number: s
            for s in await session.scalars(
                select(Student).where(Student.student_number.in_(["S001", "S002"]))
            )
        }
        a, b = students["S001"], students["S002"]
        for student, face in ((a, TWIN_A), (b, TWIN_B)):
            session.add(
                FaceEmbedding(
                    student_id=student.id, embedding=face, model_version=STUB_MODEL_VERSION
                )
            )
        if confirmed:
            low, high = sorted([a.id, b.id])
            session.add(
                ConfirmedDistinctPair(
                    university_id=a.university_id,
                    student_a_id=low,
                    student_b_id=high,
                    confirmed_by="USR-DIR",
                    reason="identical twins",
                    similarity=TWINS,
                )
            )
        await session.commit()
        return a.id, b.id


async def frames(
    api: Api, session_id: uuid.UUID, face: list[float], count: int
) -> list[live_attendance.FrameResult]:
    registry: LiveSessionRegistry = api.app.state.live_sessions
    live = registry.get(session_id)
    assert live is not None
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
                    embeddings=[tuple(face)],
                    settings=api.settings,
                    model_version=STUB_MODEL_VERSION,
                    hub=api.app.state.event_hub,
                    now=DURING_CLASS + timedelta(seconds=index),
                )
            )
    return results


async def live_session(api: Api) -> uuid.UUID:
    session_id = uuid.UUID((await start(api))["session"]["id"])
    await open_live(api, session_id)
    return session_id


async def test_confirmed_twins_too_close_to_tell_apart_go_to_the_instructor(taking: Api) -> None:
    a, b = await twins(taking, confirmed=True)
    session_id = await live_session(taking)
    # A leads B by 0.07: enough for the ordinary 0.05 margin, not for the twins' 0.10.
    face, score_a, score_b = face_leading_a_by(0.07)

    results = await frames(taking, session_id, face, count=5)
    assert all(r.marked == [] for r in results)
    assert all(r.suggested == [a] for r in results)

    state = await taking.client.get(
        f"/api/attendance/sessions/{session_id}", headers=bearer(taking.sis.instructor_token("I1"))
    )
    (suggestion,) = state.json()["suggestions"]
    assert suggestion["student_id"] == str(a)
    assert suggestion["similarity"] == pytest.approx(score_a, abs=1e-4)
    assert suggestion["twin"] == {
        "student_id": str(b),
        "name": "Student 2",
        "similarity": pytest.approx(score_b, abs=1e-4),
    }
    assert state.json()["records"] == []


async def test_a_clear_lead_still_marks_a_twin(taking: Api) -> None:
    a, _b = await twins(taking, confirmed=True)
    session_id = await live_session(taking)
    face, _, _ = face_leading_a_by(0.15)  # beyond the twins' margin
    results = await frames(taking, session_id, face, count=3)
    assert [r.marked for r in results] == [[], [], [a]]


async def test_without_a_confirmed_pair_the_ordinary_rule_applies(taking: Api) -> None:
    a, _b = await twins(taking, confirmed=False)
    session_id = await live_session(taking)
    face, _, _ = face_leading_a_by(0.07)
    results = await frames(taking, session_id, face, count=3)
    assert [r.marked for r in results] == [[], [], [a]]


async def test_a_margin_of_zero_turns_the_rule_off(taking: Api) -> None:
    a, _b = await twins(taking, confirmed=True)
    taking.settings.twin_review_margin = 0.0
    session_id = await live_session(taking)
    face, _, _ = face_leading_a_by(0.07)
    results = await frames(taking, session_id, face, count=3)
    assert [r.marked for r in results] == [[], [], [a]]


async def test_an_ordinary_suggestion_carries_no_twin(taking: Api) -> None:
    """Every suggestion payload other than a twin's is exactly as before."""
    a, _b = await twins(taking, confirmed=True)
    session_id = await live_session(taking)
    seen: list[dict[str, object]] = []
    hub = taking.app.state.event_hub
    publish = hub.publish

    def recording(event: Any) -> None:
        seen.append(dict(event.payload))
        publish(event)

    hub.publish = recording
    # 0.42 to A and 0.336 to B: a plain review, nothing to do with the twins' margin.
    face = [0.0] * DIMENSIONS
    face[6], face[30] = 0.42, math.sqrt(1 - 0.42**2)
    await frames(taking, session_id, face, count=1)

    suggestions = [payload for payload in seen if "sightings" in payload]
    assert [payload["student_id"] for payload in suggestions] == [str(a)]
    assert set(suggestions[0]) == {
        "session_id",
        "student_id",
        "name",
        "similarity",
        "sightings",
        "at",
    }
