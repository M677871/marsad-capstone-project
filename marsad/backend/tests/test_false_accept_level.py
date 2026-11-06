"""The auto-mark level (MATCH_AUTO_MARK_LEVEL; docs/ML_PIPELINE.md Part 3, R-LEVEL).

The bug it answers (2026-11-05): a camera pointed at a wall with a painting marked an absent
student present at confidence 0.54. A picture does not move, so every frame gives the same
decision and K-of-T (3 in 10 s) confirms it in three frames. With the level set, an accept that
scores below it becomes a review: the instructor sees it under "Needs your decision" and the
camera never marks it. These tests pin the rule at every boundary, its default against the
package's, the setting's parsing, and the live attendance and exam-arrival paths with the level
off and on. Real `mrsad_test` database; synthetic vectors (orthogonal axes, so every similarity is
exact).
"""

import math
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from itertools import product

import pytest
from mrsad_ml import AutoMarkConfig, MatchDecision, require_auto_mark_level
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings
from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.live_session_registry import LiveSessionRegistry
from app.features.proctoring.routes.camera_stream import open_live_exam
from app.features.proctoring.services import live_proctoring_service as live_proctoring
from app.models import (
    Attendance,
    AttendanceSession,
    Course,
    CourseSection,
    ExamSession,
    FaceEmbedding,
    SectionEnrollment,
    Student,
)
from tests.conftest import Api, build_api, make_settings
from tests.fake_inference import SEAT_BODY, SEAT_FACE, STUB_MODEL_VERSION, StubInferencePool
from tests.fake_sis import FakeSIS
from tests.test_api_attendance import DURING_CLASS, open_live, start
from tests.test_api_exams import EXAM_TIME, start_exam

DIMENSIONS = 512
ALICE = uuid.UUID(int=1)
RANK = {"reject": 0, "review": 1, "accept": 2}


def axis(index: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[index] = 1.0
    return vector


def face(*parts: tuple[int, float]) -> list[float]:
    """A unit vector with these components on these axes; the rest of its length on axis 99."""
    vector = [0.0] * DIMENSIONS
    for index, value in parts:
        vector[index] = value
    vector[99] = math.sqrt(max(0.0, 1.0 - sum(value * value for _, value in parts)))
    return vector


def decision(outcome: str, similarity: float) -> MatchDecision:
    student = None if outcome == "reject" else ALICE
    return MatchDecision(outcome, student, similarity, 0.10)  # type: ignore[arg-type]


# -- the rule ---------------------------------------------------------------------------------


def test_off_every_decision_is_returned_as_it_is() -> None:
    for outcome in ("accept", "review", "reject"):
        given = decision(outcome, 0.50)
        assert require_auto_mark_level(given, None) is given


def test_an_accept_at_or_above_the_level_stays_an_accept() -> None:
    assert require_auto_mark_level(decision("accept", 0.62), 0.62) == decision("accept", 0.62)
    assert require_auto_mark_level(decision("accept", 0.95), 0.62) == decision("accept", 0.95)


def test_an_accept_just_below_the_level_becomes_a_review_of_the_same_student() -> None:
    demoted = require_auto_mark_level(decision("accept", 0.6199999), 0.62)
    assert demoted.outcome == "review"
    assert demoted.student_id == ALICE
    assert demoted.similarity == 0.6199999
    assert demoted.runner_up == 0.10
    assert demoted.ambiguous is False


def test_a_review_or_a_reject_is_never_touched() -> None:
    for outcome, score in product(("review", "reject"), (0.10, 0.45, 0.70)):
        given = decision(outcome, score)
        assert require_auto_mark_level(given, 0.62) is given


def test_the_rule_never_makes_a_decision_less_strict() -> None:
    scores = [0.0, 0.39, 0.47, 0.5, 0.54, 0.62, 0.64, 0.7, 1.0]
    levels = [None, 0.0, 0.47, 0.5, 0.62, 0.7, 1.0]
    for outcome, score, level in product(("accept", "review", "reject"), scores, levels):
        before = decision(outcome, score)
        after = require_auto_mark_level(before, level)
        assert RANK[after.outcome] <= RANK[before.outcome]
        assert after.similarity == before.similarity
        if after.outcome != "reject":
            assert after.student_id == before.student_id


def test_the_backend_default_is_the_packages() -> None:
    assert Settings.model_fields["match_auto_mark_level"].default == AutoMarkConfig().level


def test_the_setting_reads_empty_as_off_and_refuses_a_score_outside_0_to_1() -> None:
    assert make_settings(match_auto_mark_level="").match_auto_mark_level is None
    assert make_settings(match_auto_mark_level="0.62").match_auto_mark_level == 0.62
    with pytest.raises(ValidationError):
        make_settings(match_auto_mark_level="1.5")


# -- live attendance, end to end --------------------------------------------------------------


@pytest.fixture
async def taking(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def enroll(api: Api, number: str, photos: list[list[float]]) -> uuid.UUID:
    async with api.app.state.db.sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.student_number == number))
        assert student is not None
        for photo in photos:
            session.add(
                FaceEmbedding(
                    student_id=student.id, embedding=photo, model_version=STUB_MODEL_VERSION
                )
            )
        await session.commit()
        return student.id


async def frames(api: Api, probe: list[float], count: int) -> list[live_attendance.FrameResult]:
    session_id = uuid.UUID((await start(api))["session"]["id"])
    await open_live(api, session_id)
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
                    embeddings=[tuple(probe)],
                    settings=api.settings,
                    model_version=STUB_MODEL_VERSION,
                    hub=api.app.state.event_hub,
                    now=DURING_CLASS + timedelta(seconds=index),
                )
            )
    return results


#: Three photos of one student, and a still picture that resembles all three at 0.54: it passes
#: MATCH_ACCEPT, the margin and the two-photo agreement, which is how the painting got through.
PHOTOS = [axis(6), axis(7), axis(8)]
PAINTING = face((6, 0.54), (7, 0.54), (8, 0.54))


async def test_off_a_still_picture_at_0_54_is_marked_after_three_frames(taking: Api) -> None:
    """The failure, reproduced: nothing in today's pipeline stops a static face at 0.54."""
    student = await enroll(taking, "S001", PHOTOS)
    taking.settings.match_auto_mark_level = None
    results = await frames(taking, PAINTING, count=3)
    assert [r.marked for r in results] == [[], [], [student]]


async def test_on_the_same_picture_is_only_ever_a_suggestion(taking: Api) -> None:
    student = await enroll(taking, "S001", PHOTOS)
    taking.settings.match_auto_mark_level = 0.62
    results = await frames(taking, PAINTING, count=8)
    assert all(r.marked == [] for r in results)
    assert all(r.suggested == [student] for r in results)


async def test_on_the_student_themself_is_still_marked_after_three_frames(taking: Api) -> None:
    photos = [axis(6), face((6, 0.9), (7, math.sqrt(0.19))), face((6, 0.9), (8, math.sqrt(0.19)))]
    student = await enroll(taking, "S001", photos)
    taking.settings.match_auto_mark_level = 0.62
    results = await frames(taking, axis(6), count=3)  # 1.0, 0.9, 0.9 to their three photos
    assert [r.marked for r in results] == [[], [], [student]]


async def test_on_a_score_above_the_level_marks_as_before(taking: Api) -> None:
    student = await enroll(taking, "S001", PHOTOS)
    taking.settings.match_auto_mark_level = 0.62
    results = await frames(taking, face((6, 0.66), (7, 0.66), (8, 0.0)), count=3)
    assert [r.marked for r in results] == [[], [], [student]]


async def test_on_a_face_below_review_is_still_nobody(taking: Api) -> None:
    await enroll(taking, "S001", PHOTOS)
    taking.settings.match_auto_mark_level = 0.62
    results = await frames(taking, face((6, 0.30), (7, 0.30), (8, 0.30)), count=4)
    assert all(r.marked == [] and r.suggested == [] and r.unmatched == 1 for r in results)


async def test_the_stored_confidence_is_the_best_confirming_score(taking: Api) -> None:
    student = await enroll(taking, "S001", PHOTOS)
    taking.settings.match_auto_mark_level = None
    await frames(taking, PAINTING, count=3)
    async with taking.app.state.db.sessionmaker() as session:
        row = await session.scalar(select(Attendance).where(Attendance.student_id == student))
    assert row is not None
    assert row.marked_by == "ai"
    assert row.confidence == pytest.approx(0.54, abs=1e-5)


# -- exam arrivals ----------------------------------------------------------------------------


@pytest.fixture
async def examining(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=EXAM_TIME):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def arrivals(api: Api, probe: list[float], count: int) -> list[list[uuid.UUID]]:
    body = await start_exam(api)
    exam_id = uuid.UUID(body["exam"]["id"])
    out = []
    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
        assert exam is not None
        live = await open_live_exam(session, exam, api.settings, api.app.state.live_exams)
        for index in range(count):
            result = await live_proctoring.process_exam_frame(
                session,
                exam=exam,
                live=live,
                camera_id="room-1",
                faces=[(SEAT_FACE, 0.99, tuple(probe))],
                people=[(SEAT_BODY, 0.93)],
                phones=[],
                settings=api.settings,
                model_version=STUB_MODEL_VERSION,
                hub=api.app.state.event_hub,
                now=EXAM_TIME + timedelta(seconds=index),
            )
            out.append(result.arrived)
    return out


async def an_exam_student(api: Api) -> str:
    """The student number of somebody on the exam's roster (the first CSIS222 section's)."""
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        assert course is not None
        section = await session.scalar(
            select(CourseSection.id).where(CourseSection.course_id == course.id)
        )
        number = await session.scalar(
            select(Student.student_number)
            .join(SectionEnrollment, SectionEnrollment.student_id == Student.id)
            .where(SectionEnrollment.section_id == section)
            .order_by(Student.student_number)
        )
    assert number is not None
    return number


async def test_off_a_still_picture_records_an_exam_arrival_on_one_frame(examining: Api) -> None:
    student = await enroll(examining, await an_exam_student(examining), PHOTOS)
    examining.settings.match_auto_mark_level = None
    assert await arrivals(examining, PAINTING, count=1) == [[student]]


async def test_on_a_still_picture_records_no_exam_arrival(examining: Api) -> None:
    await enroll(examining, await an_exam_student(examining), PHOTOS)
    examining.settings.match_auto_mark_level = 0.62
    assert await arrivals(examining, PAINTING, count=5) == [[], [], [], [], []]


async def test_on_the_student_themself_arrives_as_before(examining: Api) -> None:
    student = await enroll(examining, await an_exam_student(examining), PHOTOS)
    examining.settings.match_auto_mark_level = 0.62
    assert await arrivals(examining, axis(6), count=2) == [[student], []]


# -- the default (2026-11-05: "if the confidence is under 0.7 do not mark present") -------------


def test_the_default_level_is_0_70() -> None:
    assert make_settings().match_auto_mark_level == 0.70
    assert AutoMarkConfig().level == 0.70


@pytest.mark.parametrize("score", [0.50, 0.54, 0.66, 0.6999])
async def test_by_default_nobody_below_0_70_is_marked(taking: Api, score: float) -> None:
    student = await enroll(taking, "S001", PHOTOS)
    results = await frames(taking, face((6, score), (7, score), (8, score)), count=6)
    assert all(r.marked == [] for r in results)
    assert all(r.suggested == [student] for r in results)


async def test_by_default_the_student_themself_is_still_marked(taking: Api) -> None:
    student = await enroll(taking, "S001", PHOTOS)
    results = await frames(taking, face((6, 0.72), (7, 0.72), (8, 0.0)), count=3)
    assert [r.marked for r in results] == [[], [], [student]]
