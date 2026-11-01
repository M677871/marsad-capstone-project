"""The matching decision rule (D-ML-2). Pure logic: no database, no model, no photos.

These tests are the specification of when Mrsad is allowed to mark somebody present by itself
and when a human has to look, so they are written in terms of that rule rather than in terms of
the implementation.
"""

import uuid

import pytest
from mrsad_ml import Candidate, Thresholds, consistency, decide

ALICE = uuid.uuid4()
BOB = uuid.uuid4()

# Representative of the calibrated settings; the exact values live in config, not here.
THRESHOLDS = Thresholds(accept=0.62, review=0.45, margin=0.05)


def test_a_clear_strong_match_is_accepted() -> None:
    decision = decide([Candidate(ALICE, 0.80), Candidate(BOB, 0.30)], THRESHOLDS)
    assert decision.outcome == "accept"
    assert decision.student_id == ALICE
    assert decision.runner_up == 0.30


def test_a_lone_candidate_needs_no_margin() -> None:
    # A roster of one enrolled student still works: there is no runner-up to be confused with.
    decision = decide([Candidate(ALICE, 0.70)], THRESHOLDS)
    assert decision.outcome == "accept"
    assert decision.runner_up is None


def test_a_middling_score_becomes_a_suggestion_not_a_mark() -> None:
    decision = decide([Candidate(ALICE, 0.50)], THRESHOLDS)
    assert decision.outcome == "review"
    assert decision.student_id == ALICE
    assert decision.ambiguous is False


def test_a_weak_score_is_rejected_and_names_nobody() -> None:
    decision = decide([Candidate(ALICE, 0.20)], THRESHOLDS)
    assert decision.outcome == "reject"
    assert decision.student_id is None
    assert decision.similarity == 0.20


def test_two_students_that_score_almost_the_same_go_to_review() -> None:
    """Both scores clear `accept`, so without the margin this would be marked automatically.

    Lookalikes are exactly the case where a confident-looking number is worthless.
    """
    decision = decide([Candidate(ALICE, 0.81), Candidate(BOB, 0.79)], THRESHOLDS)
    assert decision.outcome == "review"
    assert decision.student_id == ALICE
    assert decision.ambiguous is True


def test_the_margin_is_measured_from_the_runner_up_not_the_threshold() -> None:
    # 0.70 vs 0.67: the runner-up is below `accept`, but only 0.03 away — inside the margin.
    assert decide([Candidate(ALICE, 0.70), Candidate(BOB, 0.67)], THRESHOLDS).outcome == "review"
    # 0.70 vs 0.60: separated by exactly the margin, so it is a mark.
    assert decide([Candidate(ALICE, 0.70), Candidate(BOB, 0.60)], THRESHOLDS).outcome == "accept"


def test_candidates_need_not_arrive_sorted() -> None:
    decision = decide([Candidate(BOB, 0.30), Candidate(ALICE, 0.80)], THRESHOLDS)
    assert decision.student_id == ALICE


def test_an_empty_roster_is_a_rejection_not_a_crash() -> None:
    decision = decide([], THRESHOLDS)
    assert decision.outcome == "reject"
    assert decision.student_id is None


@pytest.mark.parametrize(
    ("accept", "review", "margin"),
    [(0.5, 0.7, 0.05), (1.5, 0.5, 0.05), (0.7, 0.5, -0.1)],
)
def test_incoherent_thresholds_are_refused_at_construction(
    accept: float, review: float, margin: float
) -> None:
    with pytest.raises(ValueError, match=r"threshold|margin"):
        Thresholds(accept=accept, review=review, margin=margin)


def test_batch_agreement_is_the_weakest_pair_not_the_average() -> None:
    """One photo of somebody else must not average away behind several good ones."""
    assert consistency([0.9, 0.9, 0.2]) == pytest.approx(0.2)
    assert consistency([]) == 1.0
