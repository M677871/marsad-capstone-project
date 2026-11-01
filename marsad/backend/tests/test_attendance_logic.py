"""K-of-T confirmation (plan §9.2). Pure logic, frozen clock, no model and no database.

These tests are the statement of when Mrsad is allowed to mark somebody present by itself, so
they are written in those terms rather than in terms of the implementation.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from mrsad_ml import AttendanceTracker, Candidate, Thresholds

ALICE = uuid.uuid4()
BOB = uuid.uuid4()

# Stock VGGFace2's calibrated operating points (docs/ML_EVALUATION.md).
THRESHOLDS = Thresholds(accept=0.47, review=0.39, margin=0.05)
START = datetime(2026, 9, 21, 8, 5, tzinfo=UTC)


def tracker(**kwargs: object) -> AttendanceTracker:
    return AttendanceTracker(THRESHOLDS, confirm_k=3, window_seconds=10.0, **kwargs)  # type: ignore[arg-type]


def seen(similarity: float = 0.80, runner_up: float = 0.05) -> list[Candidate]:
    return [Candidate(ALICE, similarity), Candidate(BOB, runner_up)]


def test_one_good_frame_is_not_enough() -> None:
    """A single confident frame is one guess from a model, not evidence of attendance."""
    track = tracker()
    sighting = track.observe(seen(), now=START)
    assert sighting.outcome == "counting"
    assert sighting.confirmations == 1
    assert track.marked == frozenset()


def test_three_accepts_inside_the_window_mark_the_student() -> None:
    track = tracker()
    for offset in (0, 1, 2):
        sighting = track.observe(seen(), now=START + timedelta(seconds=offset))
    assert sighting.outcome == "marked"
    assert sighting.confirmations == 3
    assert track.marked == {ALICE}


def test_the_stored_confidence_is_the_best_sighting_not_the_last() -> None:
    """The instructor reviews this number, so it should describe the evidence at its clearest."""
    track = tracker()
    track.observe(seen(0.62), now=START)
    track.observe(seen(0.91), now=START + timedelta(seconds=1))
    marked = track.observe(seen(0.55), now=START + timedelta(seconds=2))
    assert marked.outcome == "marked"
    assert marked.confidence == pytest.approx(0.91)


def test_accepts_spread_too_far_apart_never_add_up() -> None:
    """Three sightings across a whole lecture are three passes-by, not a person sitting there."""
    track = tracker()
    for minute in range(6):
        sighting = track.observe(seen(), now=START + timedelta(minutes=minute))
        assert sighting.outcome == "counting"
        assert sighting.confirmations == 1
    assert track.marked == frozenset()


def test_the_window_slides_rather_than_resetting() -> None:
    track = tracker()
    track.observe(seen(), now=START)  # falls out of the window
    track.observe(seen(), now=START + timedelta(seconds=9))
    track.observe(seen(), now=START + timedelta(seconds=15))
    assert track.confirmations(ALICE, now=START + timedelta(seconds=15)) == 2
    final = track.observe(seen(), now=START + timedelta(seconds=16))
    assert final.outcome == "marked"


def test_a_borderline_score_is_only_ever_a_suggestion() -> None:
    """Between review and accept, nothing is marked however many times it is seen."""
    track = tracker()
    for offset in range(10):
        sighting = track.observe(seen(0.42), now=START + timedelta(seconds=offset))
        assert sighting.outcome == "suggested"
        assert sighting.student_id == ALICE
    assert track.marked == frozenset()


def test_a_weak_score_names_nobody() -> None:
    track = tracker()
    sighting = track.observe(seen(0.20), now=START)
    assert sighting.outcome == "ignored"
    assert sighting.student_id is None


def test_a_lookalike_pair_does_not_accumulate() -> None:
    """Both clear `accept` but sit 0.02 apart: the margin sends it to review, so K never builds."""
    track = tracker()
    for offset in range(5):
        sighting = track.observe(
            [Candidate(ALICE, 0.81), Candidate(BOB, 0.79)], now=START + timedelta(seconds=offset)
        )
        assert sighting.outcome == "suggested"
    assert track.marked == frozenset()


def test_a_student_already_present_is_not_re_marked() -> None:
    track = tracker(already_present={ALICE})
    sighting = track.observe(seen(), now=START)
    assert sighting.outcome == "already_present"
    assert track.confirmations(ALICE, now=START) == 0


def test_a_student_marked_by_the_instructor_stops_being_counted() -> None:
    track = tracker()
    track.observe(seen(), now=START)
    track.mark_externally(ALICE)
    assert track.observe(seen(), now=START + timedelta(seconds=1)).outcome == "already_present"


def test_removing_a_mark_lets_the_camera_count_again_from_zero() -> None:
    """An instructor who overrides a present mark to absent must not see it reappear instantly."""
    track = tracker()
    for offset in (0, 1, 2):
        track.observe(seen(), now=START + timedelta(seconds=offset))
    assert track.marked == {ALICE}

    track.unmark_externally(ALICE)
    after = track.observe(seen(), now=START + timedelta(seconds=3))
    assert after.outcome == "counting"
    assert after.confirmations == 1  # from zero, not from the old three


def test_two_students_are_counted_independently() -> None:
    track = tracker()
    for offset in (0, 1, 2):
        track.observe(
            [Candidate(ALICE, 0.80), Candidate(BOB, 0.05)], now=START + timedelta(seconds=offset)
        )
    assert track.marked == {ALICE}
    assert track.confirmations(BOB, now=START + timedelta(seconds=2)) == 0

    for offset in (3, 4, 5):
        last = track.observe(
            [Candidate(BOB, 0.85), Candidate(ALICE, 0.05)], now=START + timedelta(seconds=offset)
        )
    assert last.outcome == "marked"
    assert track.marked == {ALICE, BOB}


def test_an_empty_frame_changes_nothing() -> None:
    track = tracker()
    assert track.observe([], now=START).outcome == "ignored"
    assert track.marked == frozenset()


@pytest.mark.parametrize(("k", "window"), [(0, 10.0), (3, 0.0), (3, -1.0)])
def test_nonsense_settings_are_refused_at_construction(k: int, window: float) -> None:
    with pytest.raises(ValueError, match=r"confirm_k|window_seconds"):
        AttendanceTracker(THRESHOLDS, confirm_k=k, window_seconds=window)


def test_confirm_k_of_one_marks_on_the_first_accept() -> None:
    """Valid, and worth being explicit about: it is the setting that disables the guard."""
    track = AttendanceTracker(THRESHOLDS, confirm_k=1, window_seconds=10.0)
    assert track.observe(seen(), now=START).outcome == "marked"
