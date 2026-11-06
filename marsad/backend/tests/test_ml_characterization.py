"""Characterization of mrsad_ml, pinned before the 2026-11-01 architecture refactor.

docs/ML_ARCHITECTURE.md moves every piece of the package into feature folders with a layer per
concern. These tests pin what the existing tests leave open: the exact boundary of every threshold
(a value equal to it, and the floating-point arithmetic around it), the K-of-T window, the
watcher's persistence, gap and cooldown timelines, seat-zone borders, the person tracker, the
model adapters' filtering and preprocessing (with fakes standing in for the models), the
checkpoint loader, and the evaluation metrics.

Every expected value was observed on the code as it stood before the refactor, and the refactor
keeps every one. Only the public surface is imported (and `mrsad_ml.evaluation`, the evaluation
harness's own door), so these tests survive the package's internal moves unchanged. No real face
or object model is loaded: MTCNN's own small weights ship inside facenet-pytorch.
"""

import dataclasses
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import torch
from mrsad_ml import (
    ALIGNMENT_TEMPLATES,
    ALL_TYPES,
    EMBEDDING_DIMENSIONS,
    FACE_NOT_VISIBLE,
    IMAGE_SIZE,
    MULTIPLE_PERSONS,
    PERSON_CLASS,
    PHONE_CLASS,
    PHONE_DETECTED,
    QUALITY_ADVICE,
    TIER_ORDER,
    AttendanceTracker,
    Candidate,
    ConfirmationConfig,
    DetectedFace,
    Detection,
    DuplicateConfig,
    DuplicateThresholds,
    Durations,
    EmbedderConfig,
    EmbedderInfo,
    EventClosed,
    EventOpened,
    FaceDetectorConfig,
    FaceEmbedder,
    FaceQuality,
    FlipAveragingEmbedder,
    MatchDecision,
    MatchingConfig,
    ModelLoader,
    ModelUnavailableError,
    MtcnnFaceDetector,
    ObjectDetectorConfig,
    Observation,
    PersonTracker,
    ProctoringPipeline,
    ProctoringWatcher,
    QualityConfig,
    RecognitionPipeline,
    SceneDetections,
    SeatConfig,
    SeatMap,
    ThresholdMatcher,
    Thresholds,
    TrackerConfig,
    WatcherConfig,
    YoloObjectDetector,
    align_face,
    area,
    centre,
    confirmed_people,
    consistency,
    containment,
    decide,
    derived_version,
    duplicate_tier,
    file_sha256,
    intersection,
    iou,
    judge_quality,
    measure_quality,
    most_severe,
    observations_for_seat,
    review_confirmed_twins,
    seat_box_for_face,
    seat_keys,
    seat_observations,
    stack_faces,
    student_score,
    vggface2_cache_path,
)
from mrsad_ml.evaluation import metrics
from PIL import Image, ImageDraw

A, B, C = (uuid.UUID(int=n) for n in (1, 2, 3))
T0 = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
THRESHOLDS = Thresholds(accept=0.47, review=0.39, margin=0.05)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def sha256(tensor: torch.Tensor) -> str:
    return hashlib.sha256(tensor.detach().numpy().tobytes()).hexdigest()


# --------------------------------------------------------------------------------------------
# configuration and model facts
# --------------------------------------------------------------------------------------------
def test_the_model_facts() -> None:
    assert (EMBEDDING_DIMENSIONS, IMAGE_SIZE, PERSON_CLASS, PHONE_CLASS) == (512, 160, 0, 67)
    assert ALL_TYPES == ("face_not_visible", "multiple_persons", "phone_detected")
    assert (FACE_NOT_VISIBLE, MULTIPLE_PERSONS, PHONE_DETECTED) == ALL_TYPES


def test_every_config_default() -> None:
    assert dataclasses.asdict(FaceDetectorConfig()) == {
        "margin": 20,
        "min_face_size": 40,
        "min_probability": 0.95,
    }
    assert dataclasses.asdict(EmbedderConfig()) == {
        "source": "vggface2",
        "checkpoint_path": None,
        "torch_threads": None,
    }
    assert dataclasses.asdict(MatchingConfig()) == {
        "accept": 0.47,
        "review": 0.39,
        "margin": 0.05,
        "combine": "max",
    }
    assert dataclasses.asdict(DuplicateConfig()) == {
        "same_image_similarity": 0.97,
        "likely_similarity": None,
        "possible_similarity": None,
        "twin_review_margin": 0.10,
    }
    assert dataclasses.asdict(ConfirmationConfig()) == {"confirm_k": 3, "window_seconds": 10.0}
    assert dataclasses.asdict(QualityConfig()) == {
        "enabled": False,
        "min_face_size": 60.0,
        "min_sharpness": 4.0,
        "min_brightness": 45.0,
        "max_brightness": 190.0,
        "min_contrast": 18.0,
        "max_yaw": 0.6,
        "max_roll_degrees": 25.0,
        "min_probability": 0.98,
    }
    assert dataclasses.asdict(ObjectDetectorConfig()) == {
        "weights": "yolo11n.pt",
        "image_size": 640,
        "person_confidence": 0.35,
        "phone_confidence": 0.25,
        "min_person_size": 0.0,
        "min_phone_size": 0.0,
    }
    assert dataclasses.asdict(Durations()) == {
        "face_not_visible": 25.0,
        "multiple_persons": 6.0,
        "phone_detected": 3.0,
        "cooldown": 60.0,
    }
    assert dataclasses.asdict(WatcherConfig()) == {"gap_tolerance": 5.0, "clear_after": None}
    assert dataclasses.asdict(SeatConfig()) == {
        "overlap": 0.35,
        "smoothing": 0.25,
        "face_in_person": 0.5,
        "exclusive": False,
    }
    assert dataclasses.asdict(TrackerConfig()) == {
        "iou_threshold": 0.3,
        "max_misses": 5,
        "min_hits": 1,
    }


def test_config_objects_are_frozen_values() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        MatchingConfig().accept = 0.5  # type: ignore[misc]
    assert MatchingConfig(accept=0.5) == MatchingConfig(accept=0.5)


def test_each_event_type_has_its_own_duration() -> None:
    durations = Durations(
        face_not_visible=1.0, multiple_persons=2.0, phone_detected=3.0, cooldown=4.0
    )
    assert [durations.for_type(event_type) for event_type in ALL_TYPES] == [1.0, 2.0, 3.0]
    with pytest.raises(KeyError):
        durations.for_type("cooldown")  # type: ignore[arg-type]


def test_the_quality_advice_the_director_reads() -> None:
    assert QUALITY_ADVICE == {
        "too_small": "The face is too small in this photo; take it closer.",
        "too_blurry": "This photo is blurred; hold the camera still and retake it.",
        "too_dark": "This photo is too dark; retake it in better light.",
        "too_bright": "This photo is overexposed; retake it away from direct light.",
        "low_contrast": "This photo is washed out; retake it in even light.",
        "turned_away": "The face is turned away; ask the student to face the camera.",
        "tilted": "The head is tilted; ask the student to hold it upright.",
        "unsure_face": "The detector is not sure this is a clear face; retake it.",
    }


def test_the_loader_keeps_the_configuration_it_was_given() -> None:
    loader = ModelLoader()
    assert (
        loader.face_detector_config,
        loader.embedder_config,
        loader.object_detector_config,
    ) == (FaceDetectorConfig(), EmbedderConfig(), ObjectDetectorConfig())
    custom = ModelLoader(
        face_detector=FaceDetectorConfig(margin=14),
        embedder=EmbedderConfig(torch_threads=3),
        object_detector=ObjectDetectorConfig(image_size=320),
    )
    assert custom.face_detector_config.margin == 14
    assert custom.embedder_config.torch_threads == 3
    assert custom.object_detector_config.image_size == 320


# --------------------------------------------------------------------------------------------
# the identity decision, at and around every boundary
# --------------------------------------------------------------------------------------------
def summary(decision: MatchDecision) -> tuple[Any, ...]:
    return (
        decision.outcome,
        decision.student_id,
        decision.similarity,
        decision.runner_up,
        decision.ambiguous,
    )


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ([0.47], ("accept", A, 0.47, None, False)),
        ([0.4699999999], ("review", A, 0.4699999999, None, False)),
        ([0.39], ("review", A, 0.39, None, False)),
        ([0.3899999999], ("reject", None, 0.3899999999, None, False)),
        # 0.52 - 0.47 is 0.050000000000000044 in floating point: clear of the margin.
        ([0.52, 0.47], ("accept", A, 0.52, 0.47, False)),
        # 0.47 - 0.42 is 0.04999999999999999: NOT clear, so a high score becomes a review.
        ([0.47, 0.42], ("review", A, 0.47, 0.42, True)),
        ([0.8, 0.8], ("review", A, 0.8, 0.8, True)),
        ([0.38, 0.1], ("reject", None, 0.38, 0.1, False)),
        ([-0.2], ("reject", None, -0.2, None, False)),
        ([], ("reject", None, 0.0, None, False)),
    ],
)
def test_decide_at_and_around_every_boundary(
    scores: list[float], expected: tuple[Any, ...]
) -> None:
    candidates = [
        Candidate(student, score) for student, score in zip((A, B, C), scores, strict=False)
    ]
    assert summary(decide(candidates, THRESHOLDS)) == expected
    assert ThresholdMatcher(THRESHOLDS).decide(candidates) == decide(candidates, THRESHOLDS)


def test_decide_ranks_its_input_and_keeps_the_first_of_equal_scores() -> None:
    ranked = [Candidate(B, 0.3), Candidate(A, 0.9), Candidate(C, 0.9)]
    assert decide(ranked, THRESHOLDS) == MatchDecision("review", A, 0.9, 0.9, ambiguous=True)
    assert decide([Candidate(C, 0.9), Candidate(A, 0.9)], THRESHOLDS).student_id == C
    assert decide(iter([Candidate(A, 0.6)]), THRESHOLDS).outcome == "accept"


def test_thresholds_refuse_an_impossible_order() -> None:
    for bad in (
        {"accept": 0.4, "review": 0.5, "margin": 0.05},
        {"accept": 1.01, "review": 0.3, "margin": 0.0},
        {"accept": 0.5, "review": -0.01, "margin": 0.0},
    ):
        with pytest.raises(ValueError, match=r"thresholds must satisfy 0 <= review <= accept <= 1"):
            Thresholds(**bad)
    with pytest.raises(ValueError, match="margin must not be negative"):
        Thresholds(accept=0.5, review=0.4, margin=-0.01)
    assert Thresholds(accept=0.0, review=0.0, margin=0.0).accept == 0.0
    assert Thresholds(accept=1.0, review=1.0, margin=1.0).margin == 1.0
    assert ThresholdMatcher(THRESHOLDS).thresholds is THRESHOLDS


def test_the_twin_rule_at_its_margin() -> None:
    # 0.9 - 0.8 is 0.09999999999999998: inside a 0.10 margin, so the accept becomes a review.
    close = MatchDecision("accept", A, 0.9, 0.8)
    assert review_confirmed_twins(close, confirmed_distinct=True, margin=0.10) == MatchDecision(
        "review", A, 0.9, 0.8, ambiguous=True
    )
    # 0.55 - 0.45 is 0.10000000000000003: at the margin, unchanged.
    clear = MatchDecision("accept", A, 0.55, 0.45)
    assert review_confirmed_twins(clear, confirmed_distinct=True, margin=0.10) is clear
    assert review_confirmed_twins(close, confirmed_distinct=False, margin=0.10) is close
    assert review_confirmed_twins(close, confirmed_distinct=True, margin=0.0) is close
    alone = MatchDecision("accept", A, 0.9, None)
    assert review_confirmed_twins(alone, confirmed_distinct=True, margin=0.5) is alone
    review = MatchDecision("review", A, 0.42, 0.41, ambiguous=True)
    assert review_confirmed_twins(review, confirmed_distinct=True, margin=0.5) is review


def test_batch_consistency_is_the_weakest_pair() -> None:
    assert consistency([0.9, 0.61, 0.75]) == 0.61
    assert consistency([]) == 1.0
    assert consistency(iter([0.2])) == 0.2


@pytest.mark.parametrize(
    ("similarity", "same_file", "tier"),
    [
        (0.97, False, "same_photo"),
        (0.9699999, False, "likely_same_person"),
        (0.47, False, "likely_same_person"),
        (0.4699999, False, "possible_match"),
        (0.39, False, "possible_match"),
        (0.3899999, False, "none"),
        (-1.0, True, "same_photo"),
    ],
)
def test_duplicate_tiers_at_every_boundary(similarity: float, same_file: bool, tier: str) -> None:
    thresholds = DuplicateThresholds(same_image=0.97, accept=0.47, review=0.39)
    assert duplicate_tier(similarity, thresholds, same_file=same_file) == tier


def test_the_most_severe_tier_and_the_tier_order() -> None:
    assert TIER_ORDER == ("none", "possible_match", "likely_same_person", "same_photo")
    assert most_severe(["possible_match", "none", "likely_same_person"]) == "likely_same_person"
    assert most_severe([]) == "none"
    assert most_severe(iter(["same_photo", "possible_match"])) == "same_photo"
    with pytest.raises(ValueError, match=r"0 <= review <= accept <= same_image <= 1"):
        DuplicateThresholds(same_image=0.5, accept=0.6, review=0.4)
    assert DuplicateThresholds(same_image=1.0, accept=1.0, review=1.0).accept == 1.0


def test_each_scoring_rule_to_the_last_bit() -> None:
    rng = np.random.default_rng(7)
    photos = rng.normal(size=(4, 16))
    photos /= np.linalg.norm(photos, axis=1, keepdims=True)
    face = rng.normal(size=16)
    face /= np.linalg.norm(face)
    assert student_score(photos, face, "max") == -0.0044461215559296885
    assert student_score(photos, face, "mean") == -0.16392065849618065
    assert student_score(photos, face, "centroid") == -0.30464335758283384


def test_a_variant_version_to_the_last_character() -> None:
    assert derived_version("a" * 64, "flip-tta-v1") == (
        "06712f3887f0c9dc38378bff535d9b7286d3701ef99076ba8b8eaf649096f067"
    )
    assert derived_version("0" * 64, "five-point-v1:mtcnn") == (
        "731c513da8964510a4f00e3bf31cc27ff31809b8746f8dd909905c5ebcfcfb4b"
    )


# --------------------------------------------------------------------------------------------
# K-of-T
# --------------------------------------------------------------------------------------------
def accept(similarity: float, student: uuid.UUID = A) -> MatchDecision:
    return MatchDecision("accept", student, similarity, None)


def test_the_window_still_holds_a_hit_exactly_window_seconds_old() -> None:
    tracker = AttendanceTracker(THRESHOLDS, confirm_k=3, window_seconds=10.0)
    assert tracker.observe_decision(accept(0.8), now=at(0)).confirmations == 1
    assert tracker.observe_decision(accept(0.9), now=at(5)).outcome == "counting"
    marked = tracker.observe_decision(accept(0.7), now=at(10))
    assert (marked.outcome, marked.confirmations, marked.confidence, marked.similarity) == (
        "marked",
        3,
        0.9,
        0.7,
    )


def test_a_hit_a_microsecond_older_than_the_window_is_dropped() -> None:
    tracker = AttendanceTracker(THRESHOLDS, confirm_k=3, window_seconds=10.0)
    tracker.observe_decision(accept(0.8), now=at(0))
    tracker.observe_decision(accept(0.8), now=at(5))
    sighting = tracker.observe_decision(accept(0.8), now=at(10.000001))
    assert (sighting.outcome, sighting.confirmations) == ("counting", 2)
    assert tracker.confirmations(A, now=at(15.000001)) == 1
    assert tracker.confirmations(A, now=at(20.000002)) == 0
    assert tracker.confirmations(B, now=at(0)) == 0


def test_one_students_outcomes_in_order() -> None:
    tracker = AttendanceTracker(THRESHOLDS)
    rows = [
        tracker.observe([Candidate(A, score)], now=at(second))
        for second, score in enumerate([0.2, 0.42, 0.5, 0.6, 0.7, 0.8])
    ]
    assert [
        (r.outcome, r.student_id, r.similarity, r.confirmations, r.confidence) for r in rows
    ] == [
        ("ignored", None, 0.2, 0, None),
        ("suggested", A, 0.42, 0, None),
        ("counting", A, 0.5, 1, None),
        ("counting", A, 0.6, 2, None),
        ("marked", A, 0.7, 3, 0.7),
        ("already_present", A, 0.8, 0, None),
    ]
    assert tracker.marked == frozenset({A})


def test_marks_made_by_a_person_and_the_counter_reset() -> None:
    tracker = AttendanceTracker(THRESHOLDS, already_present={B})
    assert tracker.observe([Candidate(B, 0.9)], now=at(0)).outcome == "already_present"
    tracker.observe([Candidate(A, 0.9)], now=at(0))
    tracker.mark_externally(A)
    assert tracker.confirmations(A, now=at(1)) == 0
    assert A in tracker.marked
    tracker.unmark_externally(A)
    assert tracker.observe([Candidate(A, 0.9)], now=at(2)).confirmations == 1
    tracker.unmark_externally(C)
    assert tracker.marked == frozenset({B})


def test_k_of_one_and_the_refused_settings() -> None:
    assert AttendanceTracker(THRESHOLDS, confirm_k=1).observe(
        [Candidate(A, 0.5)], now=at(0)
    ).outcome == ("marked")
    with pytest.raises(ValueError, match="confirm_k must be at least 1"):
        AttendanceTracker(THRESHOLDS, confirm_k=0)
    with pytest.raises(ValueError, match="window_seconds must be positive"):
        AttendanceTracker(THRESHOLDS, window_seconds=0)
    tracker = AttendanceTracker(THRESHOLDS)
    assert tracker.confirm_k == 3
    assert tracker.window == timedelta(seconds=10)
    assert tracker.observe_decision(
        MatchDecision("accept", None, 0.9, None), now=at(0)
    ).outcome == ("ignored")


# --------------------------------------------------------------------------------------------
# the watcher: persistence, gaps, cooldown, clear_after
# --------------------------------------------------------------------------------------------
PHONE = Observation(A, PHONE_DETECTED, 0.6)


def test_an_event_opens_when_its_condition_has_held_exactly_its_duration() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=3.0))
    first = watcher.observe([PHONE], now=at(0))
    assert (first.opened, first.closed, first.pending) == ([], [], 1)
    watcher.observe([Observation(A, PHONE_DETECTED, 0.9)], now=at(1))
    assert watcher.observe([PHONE], now=at(2)).pending == 1
    opened = watcher.observe([Observation(A, PHONE_DETECTED, 0.7)], now=at(3))
    assert opened.opened == [EventOpened(A, PHONE_DETECTED, 0.9, at(0), 3.0)]
    assert opened.pending == 0
    assert watcher.is_open(A, PHONE_DETECTED)
    assert not watcher.is_open(B, PHONE_DETECTED)
    assert watcher.observe([PHONE], now=at(4)).opened == []


def test_a_gap_of_exactly_the_tolerance_continues_the_condition() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=3.0))
    watcher.observe([PHONE], now=at(0))
    assert watcher.observe([], now=at(5)).closed == []
    opened = watcher.observe([PHONE], now=at(5))
    assert opened.opened == [EventOpened(A, PHONE_DETECTED, 0.6, at(0), 5.0)]


def test_a_gap_a_microsecond_longer_starts_the_condition_again() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=3.0))
    watcher.observe([PHONE], now=at(0))
    assert watcher.observe([PHONE], now=at(5.000001)).opened == []
    opened = watcher.observe([PHONE], now=at(8.000001))
    assert opened.opened == [EventOpened(A, PHONE_DETECTED, 0.6, at(5.000001), 3.0)]


def test_quiet_frames_close_an_event_only_past_the_tolerance_then_the_cooldown_runs() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=3.0, cooldown=60.0))
    for second in range(4):
        watcher.observe([PHONE], now=at(second))
    assert watcher.observe([], now=at(8)).closed == []
    closed = watcher.observe([], now=at(8.000001))
    assert closed.closed == [EventClosed(A, PHONE_DETECTED, at(3))]
    assert not watcher.is_open(A, PHONE_DETECTED)
    # Quiet until 68.000001 s: a sighting before then is ignored, at that moment it counts again.
    assert watcher.observe([PHONE], now=at(68)).pending == 0
    assert watcher.observe([PHONE], now=at(68.000001)).pending == 1


def test_a_pending_condition_that_lapses_closes_nothing_and_starts_no_cooldown() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=3.0))
    watcher.observe([PHONE], now=at(0))
    lapsed = watcher.observe([], now=at(6))
    assert (lapsed.closed, lapsed.pending) == ([], 0)
    assert watcher.observe([PHONE], now=at(7)).pending == 1


def test_close_all_reports_only_open_events() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=1.0, face_not_visible=25.0))
    hidden = Observation(B, FACE_NOT_VISIBLE, 0.8)
    watcher.observe([PHONE, hidden], now=at(0))
    watcher.observe([PHONE, hidden], now=at(1))
    assert watcher.close_all(now=at(2)) == [EventClosed(A, PHONE_DETECTED, at(1))]
    assert not watcher.is_open(A, PHONE_DETECTED)
    after = watcher.observe([], now=at(3))
    assert (after.opened, after.closed, after.pending) == ([], [], 0)
    # close_all starts no cooldown: the same condition is watched again at once.
    assert watcher.observe([PHONE], now=at(3)).pending == 1


def test_conditions_of_different_seats_and_types_are_watched_apart() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=1.0, multiple_persons=2.0))
    frame = [
        Observation(A, PHONE_DETECTED, 0.6),
        Observation(B, PHONE_DETECTED, 0.7),
        Observation(A, MULTIPLE_PERSONS, 0.8),
    ]
    assert watcher.observe(frame, now=at(0)).pending == 3
    second = watcher.observe(frame, now=at(1))
    assert [(o.student_id, o.event_type) for o in second.opened] == [
        (A, PHONE_DETECTED),
        (B, PHONE_DETECTED),
    ]
    third = watcher.observe(frame, now=at(2))
    assert [(o.student_id, o.event_type, o.held_seconds) for o in third.opened] == [
        (A, MULTIPLE_PERSONS, 2.0)
    ]


def test_clear_after_at_its_boundary() -> None:
    keys = {(A, PHONE_DETECTED)}
    watcher = ProctoringWatcher(Durations(phone_detected=1.0), clear_after=2.0)
    watcher.observe([PHONE], now=at(0), evaluated=keys)
    assert watcher.observe([PHONE], now=at(1), evaluated=keys).opened != []
    assert watcher.observe([], now=at(2), evaluated=keys).closed == []
    assert watcher.observe([], now=at(3.999999), evaluated=keys).closed == []
    closed = watcher.observe([], now=at(4), evaluated=keys)
    assert closed.closed == [EventClosed(A, PHONE_DETECTED, at(1))]
    assert watcher.clear_after == timedelta(seconds=2)
    assert ProctoringWatcher().clear_after is None
    assert ProctoringWatcher(gap_tolerance=2.5).gap_tolerance == timedelta(seconds=2.5)


# --------------------------------------------------------------------------------------------
# seat zones, the person tracker, the per-seat checks
# --------------------------------------------------------------------------------------------
def test_a_seat_is_created_and_then_smoothed_towards_later_boxes() -> None:
    seats = SeatMap(camera_id="front")
    zone = seats.anchor(A, (0.0, 0.0, 100.0, 200.0), now=at(0))
    assert (zone.box, zone.first_seen, zone.last_confirmed, zone.confirmations, zone.camera_id) == (
        (0.0, 0.0, 100.0, 200.0),
        at(0),
        at(0),
        1,
        "front",
    )
    assert seats.anchor(A, (10.0, 0.0, 110.0, 200.0), now=at(5)) is zone
    assert zone.box == (2.5, 0.0, 102.5, 200.0)
    assert (zone.first_seen, zone.last_confirmed, zone.confirmations) == (at(0), at(5), 2)
    zone.smooth_towards((12.5, 0.0, 112.5, 200.0), weight=1.0)
    assert zone.box == (12.5, 0.0, 112.5, 200.0)


def test_the_seat_border_is_the_overlap_threshold_itself() -> None:
    seats = SeatMap(camera_id="front")
    zone = seats.anchor(A, (0.0, 0.0, 10.0, 10.0), now=at(0))
    # Exactly 35% of the new box lies inside the seat: the same seat, smoothed.
    seats.anchor(A, (0.0, 6.5, 10.0, 16.5), now=at(1))
    assert zone.box == (0.0, 1.625, 10.0, 11.625)
    # Less than 35% (none): the student moved, and the seat follows at once.
    seats.anchor(A, (50.0, 50.0, 60.0, 60.0), now=at(2))
    assert zone.box == (50.0, 50.0, 60.0, 60.0)
    assert zone.confirmations == 3


def test_which_seat_a_box_belongs_to_and_which_it_touches() -> None:
    seats = SeatMap(camera_id="front")
    seats.anchor(A, (0.0, 0.0, 100.0, 100.0), now=at(0))
    seats.anchor(B, (100.0, 0.0, 200.0, 100.0), now=at(0))
    between = (50.0, 0.0, 150.0, 100.0)
    zone = seats.zone_for(between)
    assert zone is not None
    assert zone.student_id == B  # an equal overlap: the later seat wins
    assert [z.student_id for z in seats.zones_touching(between)] == [A, B]
    assert seats.zone_for((500.0, 0.0, 600.0, 100.0)) is None
    edge = (65.0, 0.0, 165.0, 100.0)  # 35% in A's seat, 65% in B's
    assert [z.student_id for z in seats.zones_touching(edge)] == [A, B]
    zone = seats.zone_for(edge)
    assert zone is not None
    assert zone.student_id == B
    assert seats.people_in(seats.zones[A], [edge, (90.0, 0.0, 190.0, 100.0)]) == [edge]


def test_stale_seats_and_points_on_the_border() -> None:
    seats = SeatMap(camera_id="front")
    zone = seats.anchor(A, (0.0, 0.0, 10.0, 10.0), now=at(0))
    assert seats.stale(now=at(30), after=timedelta(seconds=30)) == []
    assert seats.stale(now=at(30.000001), after=timedelta(seconds=30)) == [zone]
    assert zone.contains_point((0.0, 10.0))
    assert not zone.contains_point((10.000001, 5.0))
    assert (SeatMap(camera_id="x").overlap_threshold, SeatMap(camera_id="x").smoothing) == (
        0.35,
        0.25,
    )


def test_the_tracker_matches_at_exactly_its_iou_and_forgets_after_max_misses() -> None:
    tracker = PersonTracker()
    (first,) = tracker.update([(0.0, 0.0, 10.0, 10.0)], now=at(0))
    (same,) = tracker.update([(0.0, 0.0, 10.0, 3.0)], now=at(1))  # IoU exactly 0.3
    assert (same.track_id, same.hits, same.box, same.last_seen) == (
        1,
        2,
        (0.0, 0.0, 10.0, 3.0),
        at(1),
    )
    assert first is same
    (other,) = tracker.update([(0.0, 0.0, 10.0, 0.8999)], now=at(2))  # IoU just under 0.3
    assert other.track_id == 2
    assert [(t.track_id, t.misses) for t in tracker.tracks] == [(1, 1), (2, 0)]
    for second in range(3, 7):
        tracker.update([], now=at(second))
    assert [(t.track_id, t.misses) for t in tracker.tracks] == [(1, 5), (2, 4)]
    tracker.update([], now=at(7))
    assert [(t.track_id, t.misses) for t in tracker.tracks] == [(2, 5)]
    (again,) = tracker.update([(0.0, 0.0, 10.0, 0.8999)], now=at(8))
    assert (again.track_id, again.misses, again.hits) == (2, 0, 2)
    (fresh,) = tracker.update([(500.0, 0.0, 510.0, 10.0)], now=at(9))
    assert fresh.track_id == 3
    assert (PersonTracker().iou_threshold, PersonTracker().max_misses) == (0.3, 5)


def test_confirmed_people_at_the_hit_boundary() -> None:
    tracker = PersonTracker()
    sitting, passing = (0.0, 0.0, 10.0, 10.0), (100.0, 0.0, 110.0, 10.0)
    tracker.update([sitting], now=at(0))
    tracks = tracker.update([sitting, passing], now=at(1))
    people = [(sitting, 0.9), (passing, 0.8)]
    assert confirmed_people(people, tracks, min_hits=2) == [(sitting, 0.9)]
    assert confirmed_people(people, tracks) == people
    with pytest.raises(ValueError, match="zip"):
        confirmed_people(people, tracks[:1])


SEAT = (100.0, 100.0, 300.0, 400.0)


def one_seat() -> SeatMap:
    seats = SeatMap(camera_id="front")
    seats.anchor(A, SEAT, now=at(0))
    return seats


def test_a_face_exactly_half_inside_its_person_does_not_count() -> None:
    seats = one_seat()
    half = (90.0, 120.0, 110.0, 140.0)
    assert seat_observations(seats, faces=[half], people=[(SEAT, 0.9)], phones=[]) == [
        Observation(A, FACE_NOT_VISIBLE, 0.9)
    ]
    more = (91.0, 120.0, 111.0, 140.0)
    assert seat_observations(seats, faces=[more], people=[(SEAT, 0.9)], phones=[]) == []
    assert (
        seat_observations(seats, faces=[half], people=[(SEAT, 0.9)], phones=[], face_in_person=0.4)
        == []
    )


def test_a_phone_exactly_at_the_overlap_threshold_is_in_the_seat() -> None:
    seats = one_seat()
    face = (160.0, 120.0, 240.0, 200.0)
    inside = (200.0, 393.0, 210.0, 413.0)  # 35% of it overlaps the seat
    assert seat_observations(seats, faces=[face], people=[(SEAT, 0.9)], phones=[(inside, 0.6)]) == [
        Observation(A, PHONE_DETECTED, 0.6)
    ]
    outside = (200.0, 393.5, 210.0, 413.5)  # 32.5%: no seat, so reported with no student
    assert seat_observations(
        seats, faces=[face], people=[(SEAT, 0.9)], phones=[(outside, 0.6)]
    ) == [Observation(None, PHONE_DETECTED, 0.6, outside)]


def test_the_order_and_the_confidences_of_a_frames_observations() -> None:
    seats = SeatMap(camera_id="front")
    seats.anchor(A, (0.0, 0.0, 100.0, 200.0), now=at(0))
    seats.anchor(B, (300.0, 0.0, 400.0, 200.0), now=at(0))
    people = [
        ((0.0, 0.0, 100.0, 200.0), 0.6),
        ((10.0, 0.0, 90.0, 200.0), 0.8),
        ((300.0, 0.0, 400.0, 200.0), 0.7),
    ]
    phones = [
        ((50.0, 150.0, 60.0, 170.0), 0.3),
        ((50.0, 150.0, 60.0, 170.0), 0.5),
        ((900.0, 0.0, 910.0, 10.0), 0.4),
    ]
    assert seat_observations(seats, faces=[], people=people, phones=phones) == [
        Observation(A, FACE_NOT_VISIBLE, 0.8),
        Observation(A, MULTIPLE_PERSONS, 0.8),
        Observation(A, PHONE_DETECTED, 0.5),
        Observation(B, FACE_NOT_VISIBLE, 0.7),
        Observation(None, PHONE_DETECTED, 0.4, (900.0, 0.0, 910.0, 10.0)),
    ]
    assert seat_keys(seats) == {
        (A, FACE_NOT_VISIBLE),
        (A, MULTIPLE_PERSONS),
        (A, PHONE_DETECTED),
        (B, FACE_NOT_VISIBLE),
        (B, MULTIPLE_PERSONS),
        (B, PHONE_DETECTED),
        (None, PHONE_DETECTED),
    }
    assert seat_keys(SeatMap(camera_id="empty")) == {(None, PHONE_DETECTED)}


def test_exclusive_seats_give_an_equal_overlap_to_the_later_seat() -> None:
    seats = SeatMap(camera_id="front")
    seats.anchor(A, (0.0, 0.0, 100.0, 200.0), now=at(0))
    seats.anchor(B, (100.0, 0.0, 200.0, 200.0), now=at(0))
    between = ((50.0, 0.0, 150.0, 200.0), 0.9)
    found = seat_observations(seats, faces=[], people=[between], phones=[], exclusive=True)
    assert found == [Observation(B, FACE_NOT_VISIBLE, 0.9)]
    shared = seat_observations(seats, faces=[], people=[between], phones=[])
    assert shared == [Observation(A, FACE_NOT_VISIBLE, 0.9), Observation(B, FACE_NOT_VISIBLE, 0.9)]


def test_the_seat_for_a_face_is_strictly_more_than_half_and_the_first_of_equals() -> None:
    person = (100.0, 100.0, 300.0, 400.0)
    assert seat_box_for_face((90.0, 120.0, 110.0, 140.0), [(person, 0.9)]) is None
    whole, also_whole = (80.0, 100.0, 300.0, 400.0), (0.0, 0.0, 400.0, 500.0)
    face = (160.0, 120.0, 240.0, 200.0)
    assert seat_box_for_face(face, [(whole, 0.5), (also_whole, 0.9)]) == whole
    assert seat_box_for_face(face, []) is None
    assert (
        seat_box_for_face((90.0, 120.0, 110.0, 140.0), [(person, 0.9)], face_in_person=0.49)
        == person
    )


def test_what_one_seat_says_in_one_frame() -> None:
    assert (
        observations_for_seat(
            student_id=A,
            people_in_seat=0,
            face_visible=False,
            phone_confidence=0.9,
            person_confidence=0.8,
        )
        == []
    )
    assert observations_for_seat(
        student_id=A,
        people_in_seat=2,
        face_visible=False,
        phone_confidence=0.7,
        person_confidence=0.8,
    ) == [
        Observation(A, FACE_NOT_VISIBLE, 0.8),
        Observation(A, MULTIPLE_PERSONS, 0.8),
        Observation(A, PHONE_DETECTED, 0.7),
    ]
    assert observations_for_seat(
        student_id=A,
        people_in_seat=1,
        face_visible=True,
        phone_confidence=0.0,
        person_confidence=0.8,
    ) == [Observation(A, PHONE_DETECTED, 0.0)]


def test_box_arithmetic_on_degenerate_boxes() -> None:
    assert area((5.0, 5.0, 1.0, 1.0)) == 0.0
    assert intersection((0.0, 0.0, 10.0, 10.0), (10.0, 0.0, 20.0, 10.0)) == 0.0
    assert iou((0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)) == 0.0
    assert iou((0.0, 0.0, 10.0, 10.0), (0.0, 0.0, 10.0, 10.0)) == 1.0
    assert containment((1.0, 1.0, 1.0, 5.0), (0.0, 0.0, 10.0, 10.0)) == 0.0
    assert containment((0.0, 0.0, 10.0, 10.0), (0.0, 0.0, 10.0, 3.5)) == 0.35
    assert centre((0.0, 0.0, 10.0, 4.0)) == (5.0, 2.0)


def test_small_boxes_are_dropped_below_the_minimum_and_kept_at_it() -> None:
    scene = SceneDetections(
        people=(
            Detection((0.0, 0.0, 50.0, 80.0), 0.9, "person"),
            Detection((0.0, 0.0, 49.9, 200.0), 0.8, "person"),
        ),
        phones=(
            Detection((0.0, 0.0, 10.0, 10.0), 0.5, "phone"),
            Detection((0.0, 0.0, 9.99, 30.0), 0.4, "phone"),
        ),
    )
    trimmed = scene.without_small(min_person_size=50.0, min_phone_size=10.0)
    assert [d.box for d in trimmed.people] == [(0.0, 0.0, 50.0, 80.0)]
    assert [d.box for d in trimmed.phones] == [(0.0, 0.0, 10.0, 10.0)]
    assert (scene.total, trimmed.total) == (4, 2)


# --------------------------------------------------------------------------------------------
# quality: the measurements and the verdict
# --------------------------------------------------------------------------------------------
FIXED_CROP = torch.arange(3 * 160 * 160, dtype=torch.float32).reshape(3, 160, 160) * 7919 % 256
FIVE_POINTS = ((40.0, 60.0), (80.0, 62.0), (63.0, 80.0), (45.0, 100.0), (75.0, 100.0))


def test_the_quality_measurements_to_the_last_bit() -> None:
    quality = measure_quality(FIXED_CROP, (10.0, 20.0, 110.0, 140.0), FIVE_POINTS, 0.991)
    assert quality == FaceQuality(
        sharpness=61679.94416130012,
        brightness=115.8475054296875,
        contrast=69.30523622439216,
        face_size=100.0,
        yaw=0.07490642541583835,
        roll=2.8624052261117474,
        probability=0.991,
    )


def test_quality_without_enough_landmarks_and_with_coincident_eyes() -> None:
    box = (10.0, 20.0, 110.0, 140.0)
    for landmarks in (None, (), ((40.0, 60.0), (80.0, 62.0))):
        measured = measure_quality(FIXED_CROP, box, landmarks, 0.99)
        assert (measured.yaw, measured.roll) == (0.0, 0.0)
    same_eyes = ((50.0, 50.0), (50.0, 50.0), (60.0, 70.0))
    measured = measure_quality(FIXED_CROP, box, same_eyes, 0.99)
    assert (measured.yaw, measured.roll) == (10.0, 0.0)


def test_the_quality_verdict_at_every_limit() -> None:
    config = QualityConfig()
    at_the_limits = FaceQuality(
        sharpness=4.0,
        brightness=45.0,
        contrast=18.0,
        face_size=60.0,
        yaw=0.6,
        roll=-25.0,
        probability=0.98,
    )
    assert judge_quality(at_the_limits, config).reasons == ()
    assert judge_quality(dataclasses.replace(at_the_limits, brightness=190.0), config).ok
    beyond = {
        "face_size": (59.999, "too_small"),
        "sharpness": (3.999, "too_blurry"),
        "brightness": (44.999, "too_dark"),
        "contrast": (17.999, "low_contrast"),
        "yaw": (0.6001, "turned_away"),
        "roll": (25.001, "tilted"),
        "probability": (0.979, "unsure_face"),
    }
    for field, (value, reason) in beyond.items():
        verdict = judge_quality(dataclasses.replace(at_the_limits, **{field: value}), config)
        assert verdict.reasons == (reason,)
    too_bright = dataclasses.replace(at_the_limits, brightness=190.001)
    assert judge_quality(too_bright, config).reasons == ("too_bright",)
    assert judge_quality(at_the_limits, config).quality is at_the_limits


# --------------------------------------------------------------------------------------------
# the model adapters, with fakes standing in for the models
# --------------------------------------------------------------------------------------------
class FirstPixels(torch.nn.Module):
    """Stands in for the face network: the first 512 input values of each crop."""

    def forward(self, crops: torch.Tensor) -> torch.Tensor:
        return crops.reshape(crops.shape[0], -1)[:, :512]


def test_the_embedder_normalises_the_crop_and_the_vector_to_the_last_bit() -> None:
    embedder = FaceEmbedder(FirstPixels(), EmbedderInfo(source="vggface2", model_version="b" * 64))
    vectors = embedder.embed(FIXED_CROP.unsqueeze(0).repeat(2, 1, 1, 1))
    assert tuple(vectors.shape) == (2, 512)
    assert sha256(vectors) == "0faf5ef50c44289afb2b20f442f3a7b642fd890c7a9c3f437317d4335e7bb8e7"
    assert float(vectors[0, 1]) == 0.06667973101139069
    assert not vectors.requires_grad
    with pytest.raises(ValueError, match=r"expected \(N, 3, 160, 160\), got \(3, 160, 160\)"):
        embedder.embed(FIXED_CROP)
    with pytest.raises(ValueError, match=r"got \(1, 3, 112, 112\)"):
        embedder.embed(torch.zeros((1, 3, 112, 112)))
    assert embedder.info.model_version == "b" * 64


def test_flip_averaging_embeds_the_crop_and_its_mirror_in_one_batch() -> None:
    base = FaceEmbedder(FirstPixels(), EmbedderInfo(source="vggface2", model_version="b" * 64))
    flip = FlipAveragingEmbedder(base)
    assert flip.info.model_version == derived_version("b" * 64, "flip-tta-v1")
    assert flip.info.model_version == (
        "61876388c4293f133caacf6edc5ca99dafcefa74484c7f50c6fec3c61b40f15d"
    )
    assert (flip.info.source, flip.info.dimensions) == ("vggface2", 512)
    assert sha256(flip.embed(FIXED_CROP.unsqueeze(0))) == (
        "49243961c8f9feee34912c7556c4c02fea7d0e6f192fd677cacfd3986f966072"
    )

    class Counting:
        info = EmbedderInfo(source="vggface2", model_version="c" * 64)

        def __init__(self) -> None:
            self.batches: list[torch.Tensor] = []

        def embed(self, crops: torch.Tensor) -> torch.Tensor:
            self.batches.append(crops)
            return torch.nn.functional.normalize(crops.reshape(crops.shape[0], -1)[:, :4], dim=1)

    counting = Counting()
    crops = torch.rand((2, 3, 160, 160), generator=torch.Generator().manual_seed(3))
    FlipAveragingEmbedder(counting).embed(crops)
    (batch,) = counting.batches
    assert tuple(batch.shape) == (4, 3, 160, 160)
    assert torch.equal(batch[:2], crops)
    assert torch.equal(batch[2:], torch.flip(crops, dims=[3]))


def test_alignment_to_each_template_to_the_last_bit() -> None:
    image = Image.new("RGB", (480, 400))
    draw = ImageDraw.Draw(image)
    for i in range(0, 480, 16):
        draw.line((i, 0, 480 - i, 400), fill=(i % 256, (3 * i) % 256, (7 * i) % 256), width=3)
    landmarks = ((180.0, 150.0), (260.0, 160.0), (222.0, 205.0), (190.0, 250.0), (250.0, 255.0))
    assert sorted(ALIGNMENT_TEMPLATES) == ["arcface", "mtcnn"]
    arcface = align_face(image, landmarks, ALIGNMENT_TEMPLATES["arcface"])
    mtcnn = align_face(image, landmarks, ALIGNMENT_TEMPLATES["mtcnn"])
    assert sha256(arcface) == "6ceae3413ed29634dc736d2084bc97c9435e61048bf1284b0cd54f017d1779db"
    assert sha256(mtcnn) == "0a8b7b2842c2409701d2d3c1300c9f9a8b3150541c8646da54081c2bf69c3b92"
    assert torch.equal(align_face(image, landmarks), arcface)
    assert (arcface.dtype, tuple(arcface.shape)) == (torch.float32, (3, 160, 160))


def test_crops_are_batched_in_order() -> None:
    faces = [
        DetectedFace((0.0, 0.0, 1.0, 1.0), 0.9, torch.full((3, 160, 160), float(n)))
        for n in range(3)
    ]
    batch = stack_faces(faces)
    assert tuple(batch.shape) == (3, 3, 160, 160)
    assert [float(batch[n, 0, 0, 0]) for n in range(3)] == [0.0, 1.0, 2.0]
    assert (faces[0].width, faces[0].height) == (1.0, 1.0)


class FakeMtcnn:
    """Stands in for facenet-pytorch's MTCNN: fixed detections; each crop says its box."""

    def __init__(self, boxes: Any, probabilities: Any, points: Any) -> None:
        self.boxes, self.probabilities, self.points = boxes, probabilities, points
        self.detect_calls: list[tuple[str, bool]] = []
        self.extract_calls: list[tuple[str, list[list[float]], Any]] = []

    def detect(self, image: Image.Image, landmarks: bool = False) -> Any:
        self.detect_calls.append((image.mode, landmarks))
        return self.boxes, self.probabilities, self.points

    def extract(self, image: Image.Image, boxes: Any, save_path: Any) -> Any:
        rows = np.asarray(boxes).tolist()
        self.extract_calls.append((image.mode, rows, save_path))
        crops = torch.stack([torch.full((3, 160, 160), float(row[0])) for row in rows])
        return crops[0] if len(rows) == 1 else crops


def fake_detector(mtcnn: FakeMtcnn, **config: Any) -> MtcnnFaceDetector:
    detector = MtcnnFaceDetector(**config)
    detector._mtcnn = mtcnn  # type: ignore[assignment]
    return detector


def test_the_face_detector_keeps_faces_at_its_probability_and_size_limits() -> None:
    boxes = np.asarray(
        [[0, 0, 40, 40], [1, 0, 51, 50], [2, 0, 62, 60], [3, 0, 42.99, 50], [4, 0, 44, 39.99]],
        dtype=np.float32,
    )
    probabilities = np.asarray([0.95, np.nan, 0.9499, 0.999, 0.999], dtype=object)
    probabilities[1] = None
    points = np.arange(5 * 5 * 2, dtype=np.float32).reshape(5, 5, 2)
    mtcnn = FakeMtcnn(boxes, probabilities, points)
    faces = fake_detector(mtcnn).detect(Image.new("L", (100, 100)))
    assert mtcnn.detect_calls == [("RGB", True)]
    assert mtcnn.extract_calls == [("RGB", [[0.0, 0.0, 40.0, 40.0]], None)]
    (face,) = faces
    assert (face.box, face.probability) == ((0.0, 0.0, 40.0, 40.0), 0.95)
    assert face.landmarks == ((0.0, 1.0), (2.0, 3.0), (4.0, 5.0), (6.0, 7.0), (8.0, 9.0))
    assert tuple(face.crop.shape) == (3, 160, 160)


def test_the_face_detector_orders_by_probability_keeping_equal_ones_in_place() -> None:
    boxes = np.asarray([[10, 0, 60, 50], [20, 0, 70, 50], [30, 0, 80, 50]], dtype=np.float32)
    probabilities = np.asarray([0.96, 0.99, 0.96], dtype=np.float32)
    points = np.zeros((3, 5, 2), dtype=np.float32)
    faces = fake_detector(FakeMtcnn(boxes, probabilities, points)).detect(
        Image.new("RGB", (100, 50))
    )
    assert [(face.box[0], float(face.crop[0, 0, 0])) for face in faces] == [
        (20.0, 20.0),
        (10.0, 10.0),
        (30.0, 30.0),
    ]
    assert [face.probability for face in faces] == [
        float(np.float32(0.99)),
        float(np.float32(0.96)),
        float(np.float32(0.96)),
    ]


def test_the_face_detector_with_nothing_found_and_a_configured_minimum() -> None:
    nothing = FakeMtcnn(None, [None], None)
    assert fake_detector(nothing).detect(Image.new("RGB", (10, 10))) == []
    assert nothing.extract_calls == []
    boxes = np.asarray([[0, 0, 30, 30]], dtype=np.float32)
    small = FakeMtcnn(boxes, np.asarray([0.99], dtype=np.float32), np.zeros((1, 5, 2)))
    assert fake_detector(small).detect(Image.new("RGB", (40, 40))) == []
    assert len(fake_detector(small, min_face_size=30).detect(Image.new("RGB", (40, 40)))) == 1
    # 0.875 is exact in float32, so the comparison really is "equal to the minimum".
    exact = FakeMtcnn(boxes, np.asarray([0.875], dtype=np.float32), np.zeros((1, 5, 2)))
    found = fake_detector(exact, min_face_size=30, min_probability=0.875).detect(
        Image.new("RGB", (40, 40))
    )
    assert [face.probability for face in found] == [0.875]
    # MTCNN's probabilities are float32, and NumPy 2 compares a float32 with a Python float in
    # float32: 0.9 stored as 0.89999997... still clears a 0.9 minimum. (YOLO's confidences are
    # Python floats before they are compared; see the object detector's tests.)
    float32 = FakeMtcnn(boxes, np.asarray([0.9], dtype=np.float32), np.zeros((1, 5, 2)))
    (kept,) = fake_detector(float32, min_face_size=30, min_probability=0.9).detect(
        Image.new("RGB", (40, 40))
    )
    assert kept.probability == 0.8999999761581421
    below = FakeMtcnn(boxes, np.asarray([0.8999], dtype=np.float32), np.zeros((1, 5, 2)))
    assert (
        fake_detector(below, min_face_size=30, min_probability=0.9).detect(
            Image.new("RGB", (40, 40))
        )
        == []
    )
    detector = MtcnnFaceDetector.from_config(
        FaceDetectorConfig(margin=14, min_face_size=30, min_probability=0.9)
    )
    assert (detector.min_face_size, detector.min_probability, detector._mtcnn.margin) == (
        30,
        0.9,
        14,
    )


def test_the_crop_for_a_box_asks_for_that_box_in_double_precision() -> None:
    mtcnn = FakeMtcnn(None, None, None)
    crop = fake_detector(mtcnn).crop(Image.new("L", (100, 100)), (1.5, 2.25, 50.125, 60.0))
    assert mtcnn.extract_calls == [("RGB", [[1.5, 2.25, 50.125, 60.0]], None)]
    assert tuple(crop.shape) == (3, 160, 160)


def test_the_real_face_detector_finds_nobody_in_an_empty_frame() -> None:
    assert MtcnnFaceDetector().detect(Image.new("RGB", (640, 480), (90, 90, 90))) == []


class FakeBoxes:
    """One raw Ultralytics box: class id, confidence and corners as one-element tensors."""

    def __init__(self, cls: int, conf: float, xyxy: list[float]) -> None:
        self.cls = torch.tensor([float(cls)])
        self.conf = torch.tensor([conf])
        self.xyxy = torch.tensor([xyxy])


class FakeResult:
    def __init__(self, boxes: list[FakeBoxes] | None) -> None:
        self.boxes = boxes


class FakeYolo:
    def __init__(self, results: list[FakeResult]) -> None:
        self.results = results
        self.calls: list[tuple[tuple[int, ...], dict[str, Any]]] = []

    def predict(self, frame: np.ndarray, **options: Any) -> list[FakeResult]:
        self.calls.append((tuple(frame.shape), options))
        return self.results


def fake_yolo(model: FakeYolo, **options: float) -> YoloObjectDetector:
    """A YoloObjectDetector around a fake model: Ultralytics is never loaded."""
    detector = YoloObjectDetector.__new__(YoloObjectDetector)
    detector._model = model
    detector.person_confidence = options.get("person", 0.375)
    detector.phone_confidence = options.get("phone", 0.25)
    detector.image_size = 640
    detector.min_person_size = options.get("min_person", 0.0)
    detector.min_phone_size = options.get("min_phone", 0.0)
    return detector


def test_the_object_detector_keeps_people_and_phones_at_their_confidences() -> None:
    model = FakeYolo(
        [
            FakeResult(None),
            FakeResult(
                [
                    FakeBoxes(0, 0.375, [0.0, 0.0, 100.0, 200.0]),
                    FakeBoxes(0, 0.37, [5.0, 0.0, 100.0, 200.0]),
                    FakeBoxes(67, 0.25, [10.0, 10.0, 20.0, 30.0]),
                    FakeBoxes(67, 0.24, [11.0, 10.0, 20.0, 30.0]),
                    FakeBoxes(2, 0.99, [0.0, 0.0, 1.0, 1.0]),
                ]
            ),
        ]
    )
    found = fake_yolo(model).detect(Image.new("L", (320, 240)))
    assert model.calls == [
        ((240, 320, 3), {"imgsz": 640, "conf": 0.25, "classes": [0, 67], "verbose": False})
    ]
    assert found == SceneDetections(
        people=(Detection((0.0, 0.0, 100.0, 200.0), 0.375, "person"),),
        phones=(Detection((10.0, 10.0, 20.0, 30.0), 0.25, "phone"),),
    )


def test_the_object_detector_drops_small_boxes_only_when_a_minimum_is_set() -> None:
    raw = [
        FakeResult(
            [
                FakeBoxes(0, 0.9, [0.0, 0.0, 40.0, 200.0]),
                FakeBoxes(0, 0.9, [0.0, 0.0, 60.0, 200.0]),
                FakeBoxes(67, 0.9, [0.0, 0.0, 8.0, 20.0]),
            ]
        )
    ]
    every = fake_yolo(FakeYolo(raw)).detect(Image.new("RGB", (64, 64)))
    assert (len(every.people), len(every.phones)) == (2, 1)
    trimmed = fake_yolo(FakeYolo(raw), min_person=50.0).detect(Image.new("RGB", (64, 64)))
    assert [d.box for d in trimmed.people] == [(0.0, 0.0, 60.0, 200.0)]
    assert len(trimmed.phones) == 1


def test_an_explicit_yolo_path_that_does_not_exist_is_named() -> None:
    missing = Path(__file__).resolve().parent / "no-such-folder" / "yolo11n.pt"
    with pytest.raises(ModelUnavailableError, match="YOLO weights not found at"):
        YoloObjectDetector(missing)


# --------------------------------------------------------------------------------------------
# the checkpoint loader
# --------------------------------------------------------------------------------------------
def test_a_missing_checkpoint_names_its_path(tmp_path: Path) -> None:
    with pytest.raises(ModelUnavailableError, match="face recognition checkpoint not found at"):
        FaceEmbedder.from_checkpoint(tmp_path / "absent.pth")


def test_a_checkpoint_that_is_not_a_state_dict_is_refused(tmp_path: Path) -> None:
    listed = tmp_path / "listed.pth"
    torch.save([1, 2], listed)
    with pytest.raises(
        ModelUnavailableError, match=r"listed\.pth: expected a state_dict, got list"
    ):
        FaceEmbedder.from_checkpoint(listed)
    settings_only = tmp_path / "settings.pth"
    torch.save({"epoch": 3, "lr": 0.1}, settings_only)
    with pytest.raises(
        ModelUnavailableError,
        match=r"settings\.pth: not a state_dict and contains none of "
        r"\('backbone_state_dict', 'state_dict', 'model_state_dict'\)",
    ):
        FaceEmbedder.from_checkpoint(settings_only)


def test_a_state_dict_for_another_network_is_refused(tmp_path: Path) -> None:
    other = tmp_path / "other.pth"
    torch.save({"conv.weight": torch.zeros(1)}, other)
    with pytest.raises(ModelUnavailableError, match=r"other\.pth does not match InceptionResnetV1"):
        FaceEmbedder.from_checkpoint(other)


def test_a_wrapped_backbone_loads_dropping_only_its_classifier(tmp_path: Path) -> None:
    from facenet_pytorch import InceptionResnetV1

    state = InceptionResnetV1(pretrained=None, classify=True, num_classes=4).state_dict()
    assert sum(key.startswith("logits.") for key in state) == 2
    path = tmp_path / "wrapped.pth"
    torch.save({"backbone_state_dict": state, "epoch": 7}, path)
    embedder = FaceEmbedder.from_checkpoint(path)
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    assert embedder.info == EmbedderInfo("finetuned", expected, 512, 2)
    assert file_sha256(path) == expected
    vector = embedder.embed(torch.zeros((1, 3, 160, 160)))
    assert tuple(vector.shape) == (1, 512)


def test_the_stock_weights_are_looked_up_in_torch_hub_then_in_the_old_layout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    hub, home = tmp_path / "hub", tmp_path / "home"
    monkeypatch.setattr(torch.hub, "get_dir", lambda: str(hub))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    assert vggface2_cache_path() is None
    old = home / ".cache" / "torch" / "checkpoints" / "20180402-114759-vggface2.pt"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    assert vggface2_cache_path() == old
    new = hub / "checkpoints" / "20180402-114759-vggface2.pt"
    new.parent.mkdir(parents=True)
    new.write_bytes(b"new")
    assert vggface2_cache_path() == new


# --------------------------------------------------------------------------------------------
# the pipelines: what they call, in what order
# --------------------------------------------------------------------------------------------
def test_the_pipelines_call_their_parts_in_order() -> None:
    calls: list[str] = []
    face = DetectedFace((160.0, 120.0, 240.0, 200.0), 0.99, FIXED_CROP, FIVE_POINTS)

    class Detector:
        def detect(self, image: Image.Image) -> list[DetectedFace]:
            calls.append("faces")
            return [face, face]

    class Embedder:
        info = EmbedderInfo(source="vggface2", model_version="d" * 64)

        def embed(self, crops: torch.Tensor) -> torch.Tensor:
            calls.append(f"embed {crops.shape[0]}")
            return torch.ones((crops.shape[0], 512))

    class Objects:
        def detect(self, image: Image.Image) -> SceneDetections:
            calls.append("objects")
            return SceneDetections(people=(), phones=())

    recognition = RecognitionPipeline(Detector(), Embedder())
    measured = recognition.faces(Image.new("RGB", (8, 8)), embed=False, quality=True)
    assert [f.embedding for f in measured] == [(), ()]
    assert measured[0].quality == measure_quality(FIXED_CROP, face.box, FIVE_POINTS, 0.99)
    assert calls == ["faces"]
    ProctoringPipeline(recognition, Objects()).scene(Image.new("RGB", (8, 8)), embed_faces=True)
    assert calls == ["faces", "faces", "embed 2", "objects"]
    assert recognition.info.model_version == "d" * 64


# --------------------------------------------------------------------------------------------
# the evaluation metrics, on a fixed synthetic set
# --------------------------------------------------------------------------------------------
def test_the_evaluation_metrics_to_the_last_bit() -> None:
    rng = np.random.default_rng(11)
    identities: list[str] = []
    enrollable: list[bool] = []
    rows: list[np.ndarray] = []
    for person in range(6):
        centre_vector = rng.normal(size=16)
        for _ in range(6):
            vector = centre_vector + 0.45 * rng.normal(size=16)
            rows.append(vector / np.linalg.norm(vector))
            identities.append(f"person_{person}")
            enrollable.append(True)
    for stranger in range(10):
        vector = rng.normal(size=16)
        rows.append(vector / np.linalg.norm(vector))
        identities.append(f"stranger_{stranger}")
        enrollable.append(False)
    vectors = np.asarray(rows)
    mask = np.ones(len(rows), dtype=bool)
    mask[7] = False
    single = [True] * len(rows)
    single[1] = False
    single[13] = False

    verification = metrics.verification(
        vectors, mask, identities, enrollable, accept=0.47, review=0.39
    )
    gallery = metrics.build_gallery(
        vectors, mask, identities, enrollable, single, photos=3, consistency=0.6
    )
    unknown_pool = [i for i, person in enumerate(enrollable) if not person and mask[i]]
    tally, used = metrics.identification(
        vectors, gallery, unknown_pool, THRESHOLDS, roster_size=4, rosters=5, unknown_per_roster=6
    )
    mean_tally, _ = metrics.identification(
        vectors,
        gallery,
        unknown_pool,
        THRESHOLDS,
        roster_size=4,
        rosters=5,
        unknown_per_roster=6,
        combine="mean",
    )
    sessions = metrics.sessions(
        vectors, mask, used[:3], identities, THRESHOLDS, confirm_k=3, window_seconds=10.0
    )
    observed = {
        "verification": verification,
        "gallery": {
            "enrolled": [
                (e.name, str(e.student_id), e.enrollment, e.queries) for e in gallery.enrolled
            ],
            "too_few": gallery.too_few_single_face_photos,
            "refused": gallery.refused_inconsistent,
            "no_query": gallery.no_query_left,
            "skipped": gallery.skipped_photos_not_single,
            "weakest": gallery.weakest_pairs,
        },
        "tally": tally.as_dict(),
        "mean_tally": mean_tally.as_dict(),
        "used": [([s.name for s in roster], unknown) for roster, unknown in used],
        "sessions": sessions,
    }
    assert (verification["genuine_pairs"], verification["impostor_pairs"]) == (85, 905)
    assert verification["eer"] == 0.0005524861878453039
    assert (len(gallery.enrolled), gallery.skipped_photos_not_single) == (6, 2)
    assert isinstance(gallery, metrics.Gallery)
    assert isinstance(gallery.enrolled[0], metrics.Enrolled)
    encoded = json.dumps(observed, sort_keys=True, default=str).encode()
    assert hashlib.sha256(encoded).hexdigest() == (
        "818b6d45bf9ae4bead1e5e3780e072fc1d81daa8703c61b0054a439ee30fcca3"
    )
