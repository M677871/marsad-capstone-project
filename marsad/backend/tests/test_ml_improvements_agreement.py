"""Two-photo agreement (MATCH_TWO_PHOTO_AGREEMENT; docs/ML_PIPELINE.md, R-AGREE).

A face is matched to the student whose best photo it resembles most, as before. With the rule on,
the mean of that student's two best photos must clear the same thresholds: below MATCH_REVIEW the
face is rejected, below MATCH_ACCEPT an accept becomes a review. These tests pin the rule at every
boundary, the search that feeds it against a numpy reference, its default against the package's,
and the live attendance path with the switch on and off. Real `mrsad_test` database; synthetic
vectors (orthogonal axes, so every similarity is exact).
"""

import math
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from itertools import product

import numpy as np
import pytest
from mrsad_ml import (
    AgreementConfig,
    Candidate,
    MatchDecision,
    Thresholds,
    decide,
    require_agreement,
    two_best_mean,
)
from sqlalchemy import select

from app.core.config import Settings
from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.live_session_registry import LiveSessionRegistry
from app.features.enrollment.repositories.embedding_repository import best_photo_similarities
from app.features.enrollment.services.agreement_service import guard_photo_agreement
from app.models import AttendanceSession, FaceEmbedding, Student
from tests.conftest import Api, build_api, make_settings
from tests.fake_inference import OTHER_MODEL_VERSION, STUB_MODEL_VERSION, StubInferencePool
from tests.fake_sis import FakeSIS
from tests.test_api_attendance import DURING_CLASS, open_live, start

DIMENSIONS = 512
THRESHOLDS = Thresholds(accept=0.47, review=0.39, margin=0.05)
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


def accepted(similarity: float = 0.60) -> MatchDecision:
    return MatchDecision("accept", ALICE, similarity, None)


# -- the rule ---------------------------------------------------------------------------------


def test_the_two_best_photos_are_averaged() -> None:
    assert two_best_mean([0.5]) == 0.5
    assert two_best_mean([0.2, 0.6]) == pytest.approx(0.4)
    assert two_best_mean([0.1, 0.9, 0.3, 0.7, 0.2]) == pytest.approx(0.8)
    assert two_best_mean([0.7, 0.9, 0.1]) == two_best_mean([0.1, 0.7, 0.9])
    with pytest.raises(ValueError, match="at least one photo"):
        two_best_mean([])


def test_agreement_at_or_above_accept_keeps_an_accept() -> None:
    assert require_agreement(accepted(), 0.47, THRESHOLDS) == accepted()
    assert require_agreement(accepted(), 0.90, THRESHOLDS) == accepted()


def test_agreement_just_below_accept_makes_it_a_review() -> None:
    decision = require_agreement(accepted(0.61), 0.4699, THRESHOLDS)
    assert decision == MatchDecision("review", ALICE, 0.61, None)


def test_agreement_below_review_rejects_the_face() -> None:
    decision = require_agreement(accepted(0.61), 0.3899, THRESHOLDS)
    assert decision == MatchDecision("reject", None, 0.61, None)


def test_a_review_stays_a_review_at_the_review_threshold_and_is_rejected_below_it() -> None:
    review = MatchDecision("review", ALICE, 0.42, 0.30)
    assert require_agreement(review, 0.39, THRESHOLDS) == review
    assert require_agreement(review, 0.3899, THRESHOLDS) == MatchDecision(
        "reject", None, 0.42, 0.30
    )


def test_a_reject_or_an_unknown_agreement_is_left_alone() -> None:
    reject = MatchDecision("reject", None, 0.2, None)
    assert require_agreement(reject, 0.0, THRESHOLDS) is reject
    assert require_agreement(accepted(), None, THRESHOLDS) == accepted()


def test_the_rule_never_makes_a_decision_less_strict() -> None:
    scores = (0.30, 0.385, 0.39, 0.45, 0.47, 0.50, 0.80)
    agreements = (0.0, 0.3899, 0.39, 0.4699, 0.47, 0.6, 1.0)
    for best, runner_up, agreement in product(scores, (*scores, None), agreements):
        candidates = [Candidate(ALICE, best)]
        if runner_up is not None:
            candidates.append(Candidate(uuid.UUID(int=2), runner_up))
        before = decide(candidates, THRESHOLDS)
        after = require_agreement(before, agreement, THRESHOLDS)
        assert RANK[after.outcome] <= RANK[before.outcome]
        assert after.similarity == before.similarity
        assert after.runner_up == before.runner_up
        if after.outcome != "reject":
            assert after.student_id == before.student_id


def test_the_backend_default_is_the_packages() -> None:
    assert Settings.model_fields["match_two_photo_agreement"].default == AgreementConfig().enabled


# -- the search and the guard -----------------------------------------------------------------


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
        session.add(
            FaceEmbedding(
                student_id=student.id, embedding=axis(98), model_version=OTHER_MODEL_VERSION
            )
        )
        await session.commit()
        return student.id


async def test_the_search_returns_the_two_most_similar_photos_as_numpy_does(taking: Api) -> None:
    photos = [axis(6), face((6, 0.9), (7, 0.3)), face((6, 0.2), (8, 0.5))]
    student = await enroll(taking, "S001", photos)
    await enroll(taking, "S002", [axis(6)])  # another student's identical photo is not theirs
    probe = face((6, 0.8), (7, 0.1), (8, 0.3))
    async with taking.app.state.db.sessionmaker() as session:
        found = await best_photo_similarities(
            session, student_id=student, model_version=STUB_MODEL_VERSION, embedding=probe
        )
        everything = await best_photo_similarities(
            session,
            student_id=student,
            model_version=STUB_MODEL_VERSION,
            embedding=probe,
            limit=10,
        )
    reference = sorted((float(np.dot(p, probe)) for p in photos), reverse=True)
    # pgvector stores float32; the reference is float64. The other model_version is never read.
    assert found == pytest.approx(reference[:2], abs=1e-5)
    assert everything == pytest.approx(reference, abs=1e-5)


async def test_the_guard_asks_nothing_when_off_and_holds_the_decision_when_on(taking: Api) -> None:
    student = await enroll(taking, "S001", [axis(6), axis(7), axis(8)])
    probe = face((6, 0.60), (7, 0.20), (8, 0.20))  # 0.60 to one photo, 0.20 to the others
    decision = MatchDecision("accept", student, 0.60, None)
    async with taking.app.state.db.sessionmaker() as session:
        off = await guard_photo_agreement(
            session,
            decision,
            embedding=probe,
            model_version=STUB_MODEL_VERSION,
            thresholds=THRESHOLDS,
            enabled=False,
        )
        on = await guard_photo_agreement(
            session,
            decision,
            embedding=probe,
            model_version=STUB_MODEL_VERSION,
            thresholds=THRESHOLDS,
            enabled=True,
        )
    assert off is decision
    assert on.outcome == "review"  # two-best mean 0.40: above MATCH_REVIEW, below MATCH_ACCEPT
    assert on.student_id == student
    assert on.similarity == 0.60


# -- live attendance, end to end --------------------------------------------------------------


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


ONE_PHOTO_LOOK_ALIKE = face((6, 0.60), (7, 0.20), (8, 0.20))  # two-best mean 0.40: a review
FAR_LOOK_ALIKE = face((6, 0.50), (7, 0.10), (8, 0.10))  # two-best mean 0.30: nothing


@pytest.mark.parametrize("probe", [ONE_PHOTO_LOOK_ALIKE, FAR_LOOK_ALIKE])
async def test_off_a_face_like_one_photo_is_marked_as_today(
    taking: Api, probe: list[float]
) -> None:
    student = await enroll(taking, "S001", [axis(6), axis(7), axis(8)])
    taking.settings.match_two_photo_agreement = False
    taking.settings.match_auto_mark_level = None  # this rule alone (level default 0.70 since 11-05)
    results = await frames(taking, probe, count=3)
    assert [r.marked for r in results] == [[], [], [student]]


async def test_on_a_face_like_one_photo_only_is_a_suggestion_not_a_mark(taking: Api) -> None:
    student = await enroll(taking, "S001", [axis(6), axis(7), axis(8)])
    taking.settings.match_two_photo_agreement = True
    results = await frames(taking, ONE_PHOTO_LOOK_ALIKE, count=5)
    assert all(r.marked == [] for r in results)
    assert all(r.suggested == [student] for r in results)


async def test_on_a_face_far_from_the_other_photos_is_nobody(taking: Api) -> None:
    await enroll(taking, "S001", [axis(6), axis(7), axis(8)])
    taking.settings.match_two_photo_agreement = True
    results = await frames(taking, FAR_LOOK_ALIKE, count=5)
    assert all(r.marked == [] and r.suggested == [] and r.unmatched == 1 for r in results)


async def test_on_the_student_themself_is_still_marked(taking: Api) -> None:
    photos = [axis(6), face((6, 0.9), (7, math.sqrt(0.19))), face((6, 0.9), (8, math.sqrt(0.19)))]
    student = await enroll(taking, "S001", photos)
    taking.settings.match_two_photo_agreement = True
    results = await frames(taking, axis(6), count=3)  # 1.0, 0.9, 0.9 to their three photos
    assert [r.marked for r in results] == [[], [], [student]]


async def test_a_single_photo_student_is_held_to_that_photo(taking: Api) -> None:
    """With one photo the two-best mean is that photo's score: the rule changes nothing."""
    student = await enroll(taking, "S001", [axis(6)])
    taking.settings.match_two_photo_agreement = True
    taking.settings.match_auto_mark_level = None  # this rule alone (level default 0.70 since 11-05)
    results = await frames(taking, face((6, 0.60)), count=3)
    assert [r.marked for r in results] == [[], [], [student]]
