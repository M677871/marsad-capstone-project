"""The pure halves of the duplicate check and the twin rule, through mrsad_ml's public surface;
and the one refusal that must not name the student it matched."""

import uuid
from datetime import UTC, datetime

import pytest
from mrsad_ml import (
    DuplicateConfig,
    DuplicateThresholds,
    MatchDecision,
    duplicate_tier,
    most_severe,
    review_confirmed_twins,
)
from sqlalchemy import select

from app.core.auth import SISClaims
from app.core.enums import Role
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.enrollment.services.duplicate_service import DuplicateMatch, resolve
from app.models import Student, University
from tests.conftest import Api, build_api, make_settings
from tests.fake_inference import StubInferencePool
from tests.fake_sis import FakeSIS

THRESHOLDS = DuplicateThresholds(same_image=0.97, accept=0.47, review=0.39)


@pytest.mark.parametrize(
    ("similarity", "tier"),
    [
        (1.0, "same_photo"),
        (0.97, "same_photo"),
        (0.9699, "likely_same_person"),
        (0.47, "likely_same_person"),
        (0.4699, "possible_match"),
        (0.39, "possible_match"),
        (0.3899, "none"),
        (-0.2, "none"),
    ],
)
def test_tiers_start_at_their_thresholds(similarity: float, tier: str) -> None:
    assert duplicate_tier(similarity, THRESHOLDS) == tier


def test_the_same_file_is_the_same_photo_whatever_the_score() -> None:
    assert duplicate_tier(0.1, THRESHOLDS, same_file=True) == "same_photo"


@pytest.mark.parametrize(
    "values", [(0.97, 0.47, 0.5), (0.4, 0.47, 0.39), (1.1, 0.47, 0.39), (0.97, 0.47, -0.1)]
)
def test_thresholds_must_be_ordered(values: tuple[float, float, float]) -> None:
    same_image, accept, review = values
    with pytest.raises(ValueError, match="thresholds"):
        DuplicateThresholds(same_image=same_image, accept=accept, review=review)


def test_the_most_severe_tier_wins() -> None:
    assert most_severe(["possible_match", "same_photo", "none"]) == "same_photo"
    assert most_severe(["possible_match", "likely_same_person"]) == "likely_same_person"
    assert most_severe([]) == "none"


A, B = uuid.uuid4(), uuid.uuid4()


@pytest.mark.parametrize(
    ("decision", "distinct", "margin", "outcome"),
    [
        (MatchDecision("accept", A, 0.90, 0.83), True, 0.10, "review"),  # twins, too close
        (MatchDecision("accept", A, 0.90, 0.79), True, 0.10, "accept"),  # a clear lead
        (MatchDecision("accept", A, 0.90, 0.83), False, 0.10, "accept"),  # not a confirmed pair
        (MatchDecision("accept", A, 0.90, 0.83), True, 0.0, "accept"),  # the rule is off
        (MatchDecision("accept", A, 0.90, None), True, 0.10, "accept"),  # nobody else in reach
        (MatchDecision("review", A, 0.42, 0.40), True, 0.10, "review"),  # never touches others
        (MatchDecision("reject", None, 0.20, 0.10), True, 0.10, "reject"),
    ],
)
def test_the_twin_rule_only_ever_turns_an_accept_into_a_review(
    decision: MatchDecision, distinct: bool, margin: float, outcome: str
) -> None:
    guarded = review_confirmed_twins(decision, confirmed_distinct=distinct, margin=margin)
    assert guarded.outcome == outcome
    assert guarded.student_id == decision.student_id
    if outcome != decision.outcome:
        assert guarded.ambiguous is True


def test_the_backend_defaults_are_the_packages_duplicate_settings() -> None:
    from app.core.config import Settings

    default = {name: field.default for name, field in Settings.model_fields.items()}
    config = DuplicateConfig()
    assert default["duplicate_same_image_similarity"] == config.same_image_similarity
    assert default["duplicate_likely_similarity"] == config.likely_similarity
    assert default["duplicate_possible_similarity"] == config.possible_similarity
    assert default["twin_review_margin"] == config.twin_review_margin


@pytest.mark.parametrize(
    "overrides",
    [
        {"duplicate_same_image_similarity": 0.40},  # below MATCH_ACCEPT
        {"duplicate_likely_similarity": 0.98},  # above the same-image tier
        {"duplicate_possible_similarity": 0.60},  # above MATCH_ACCEPT, the default likely tier
        {"duplicate_likely_similarity": 0.70, "duplicate_possible_similarity": 0.72},
    ],
)
def test_the_duplicate_tiers_must_stay_ordered(overrides: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="duplicate tiers must be ordered"):
        make_settings(**overrides)


def test_an_empty_tier_setting_means_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """.env.example leaves them empty; a copy of it must start."""
    monkeypatch.setenv("DUPLICATE_LIKELY_SIMILARITY", "")
    monkeypatch.setenv("DUPLICATE_POSSIBLE_SIMILARITY", " ")
    settings = make_settings()
    assert (settings.duplicate_likely_similarity, settings.duplicate_possible_similarity) == (
        None,
        None,
    )


def test_unset_tiers_reuse_the_matchers_thresholds_and_set_ones_win() -> None:
    from app.features.enrollment.services.duplicate_service import thresholds_from

    assert thresholds_from(make_settings()) == DuplicateThresholds(
        same_image=0.97, accept=0.47, review=0.39
    )
    tuned = make_settings(duplicate_likely_similarity=0.75, duplicate_possible_similarity=0.65)
    assert thresholds_from(tuned) == DuplicateThresholds(same_image=0.97, accept=0.75, review=0.65)
    # Attendance keeps its own: the matcher's thresholds are untouched.
    assert (tuned.match_accept, tuned.match_review) == (0.47, 0.39)


# -- privacy: a match the user may not see is not named ---------------------------------------


@pytest.fixture
async def university(fake_sis: FakeSIS) -> Api:  # type: ignore[misc]
    async for context in build_api(make_settings(), fake_sis):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def test_a_match_the_user_may_not_see_gets_the_generic_message(university: Api) -> None:
    async with university.app.state.db.sessionmaker() as session:
        tenant = await session.scalar(
            select(University).where(University.sis_university_id == "U1")
        )
        students = {s.student_number: s for s in await session.scalars(select(Student))}
        # An instructor with no section of their own can see nobody.
        nobody = Principal(
            token="t",
            claims=SISClaims(
                user_id="USR-NEW",
                role=Role.INSTRUCTOR,
                university_id="U1",
                expires_at=datetime.now(UTC),
            ),
            university=tenant,  # type: ignore[arg-type]
            instructor=None,
        )
        match = DuplicateMatch(
            student_id=students["S001"].id,
            similarity=0.8,
            tier="likely_same_person",
            same_file=False,
            photos=(0,),
        )
        with pytest.raises(APIError) as refused:
            await resolve(
                session,
                principal=nobody,
                student=students["S002"],
                matches=[match],
                confirm_possible_match=False,
                confirm_distinct_from=[students["S001"].id],
                distinct_reason="twins",
            )
    error = refused.value
    assert error.status_code == 409
    assert error.code == "duplicate_face"
    assert error.message == "This face is already enrolled for another student."
    assert error.details is not None
    assert error.details["matches"] == []
    assert error.details["hidden_matches"] == 1
    assert error.details["can_confirm_distinct"] is False
