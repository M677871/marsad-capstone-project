"""The options added to mrsad_ml in the accuracy work (docs/ML_PIPELINE.md, Step 2).

Every option is configuration, and every default is the platform's earlier behaviour, so most
tests here check two things: the default changes nothing, and the option does what it says.
No model is loaded.
"""

import math
import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
import torch
from mrsad_ml import (
    ALIGNMENT_TEMPLATES,
    FACE_NOT_VISIBLE,
    MULTIPLE_PERSONS,
    PHONE_DETECTED,
    QUALITY_ADVICE,
    ConfirmationConfig,
    Detection,
    Durations,
    EventType,
    FaceDetectorConfig,
    FaceQuality,
    MatchingConfig,
    ObjectDetectorConfig,
    Observation,
    PersonTracker,
    ProctoringWatcher,
    QualityConfig,
    SceneDetections,
    SeatConfig,
    SeatMap,
    TrackerConfig,
    WatcherConfig,
    align_face,
    confirmed_people,
    derived_version,
    judge_quality,
    measure_quality,
    seat_keys,
    seat_observations,
    student_score,
)
from PIL import Image, ImageDraw

T0 = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
ALICE, BOB = uuid.uuid4(), uuid.uuid4()


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


# -- the backend's defaults are the package's ----------------------------------------------


def test_the_backend_defaults_are_the_packages_calibrated_ones() -> None:
    """Two places hold the tuned numbers (the backend's Settings, read from the environment, and
    mrsad_ml's config). This keeps them from drifting apart."""
    from app.core.config import Settings

    default = {name: field.default for name, field in Settings.model_fields.items()}
    matching, confirmation = MatchingConfig(), ConfirmationConfig()
    detector, objects, durations = FaceDetectorConfig(), ObjectDetectorConfig(), Durations()
    assert (default["match_accept"], default["match_review"], default["match_margin"]) == (
        matching.accept,
        matching.review,
        matching.margin,
    )
    assert default["match_combine"] == matching.combine
    assert (default["confirm_k"], default["confirm_window_seconds"]) == (
        confirmation.confirm_k,
        confirmation.window_seconds,
    )
    assert (
        default["mtcnn_margin"],
        default["mtcnn_min_face_size"],
        default["mtcnn_min_probability"],
    ) == (detector.margin, detector.min_face_size, detector.min_probability)
    assert (
        default["yolo_weights"],
        default["yolo_image_size"],
        default["yolo_person_confidence"],
        default["yolo_phone_confidence"],
    ) == (objects.weights, objects.image_size, objects.person_confidence, objects.phone_confidence)
    assert (
        default["proctor_face_not_visible_seconds"],
        default["proctor_multiple_persons_seconds"],
        default["proctor_phone_seconds"],
        default["proctor_cooldown_seconds"],
    ) == (
        durations.face_not_visible,
        durations.multiple_persons,
        durations.phone_detected,
        durations.cooldown,
    )


# -- scoring a student's several photos ----------------------------------------------------


def test_a_student_scores_by_their_best_photo_their_average_or_their_centroid() -> None:
    photos = np.eye(4)[:2]  # two orthogonal unit vectors
    face = np.eye(4)[0]  # identical to the first photo
    assert student_score(photos, face, "max") == pytest.approx(1.0)
    assert student_score(photos, face, "mean") == pytest.approx(0.5)
    assert student_score(photos, face, "centroid") == pytest.approx(1 / math.sqrt(2))


def test_an_unknown_scoring_rule_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown combine"):
        student_score(np.eye(4)[:2], np.eye(4)[0], "median")  # type: ignore[arg-type]


# -- model_version for pipeline variants ---------------------------------------------------


def test_a_variant_gets_its_own_model_version_that_fits_the_column() -> None:
    base = "a" * 64
    flipped = derived_version(base, "flip-tta-v1")
    assert len(flipped) == 64
    assert all(c in "0123456789abcdef" for c in flipped)
    assert flipped != base
    assert flipped == derived_version(base, "flip-tta-v1")  # deterministic: workers agree
    assert flipped != derived_version(base, "five-point-v1:mtcnn")


# -- the tracker ---------------------------------------------------------------------------


def test_a_track_counts_the_frames_it_was_matched_in() -> None:
    tracker = PersonTracker()
    box = (0.0, 0.0, 100.0, 200.0)
    for second in range(3):
        (track,) = tracker.update([box], now=at(second))
    assert track.hits == 3


def test_confirmed_people_drops_a_person_seen_for_too_few_frames() -> None:
    tracker = PersonTracker()
    sitting = ((0.0, 0.0, 100.0, 200.0), 0.9)
    passing = ((300.0, 0.0, 400.0, 200.0), 0.6)
    tracker.update([sitting[0]], now=at(0))
    people = [sitting, passing]
    tracks = tracker.update([box for box, _ in people], now=at(1))

    assert TrackerConfig.min_hits == 1
    assert confirmed_people(people, tracks) == people  # the default keeps everybody
    assert confirmed_people(people, tracks, min_hits=2) == [sitting]


# -- seat checks: exclusive assignment -----------------------------------------------------


def two_seats() -> SeatMap:
    seats = SeatMap(camera_id="front")
    seats.anchor(ALICE, (0.0, 0.0, 100.0, 200.0), now=T0)
    seats.anchor(BOB, (100.0, 0.0, 200.0, 200.0), now=T0)
    return seats


def test_a_neighbour_leaning_in_is_a_second_person_unless_seats_are_exclusive() -> None:
    seats = two_seats()
    alice = ((0.0, 0.0, 100.0, 200.0), 0.9)
    bob_leaning = ((60.0, 0.0, 160.0, 200.0), 0.9)  # 40% in Alice's seat, 60% in his own
    faces = [(30.0, 10.0, 70.0, 50.0), (90.0, 10.0, 130.0, 50.0)]

    shared = seat_observations(seats, faces=faces, people=[alice, bob_leaning], phones=[])
    assert SeatConfig.exclusive is False
    assert (ALICE, MULTIPLE_PERSONS) in {(o.student_id, o.event_type) for o in shared}

    exclusive = seat_observations(
        seats, faces=faces, people=[alice, bob_leaning], phones=[], exclusive=True
    )
    assert [(o.student_id, o.event_type) for o in exclusive] == []


def test_exclusive_seats_still_see_two_people_in_one_seat() -> None:
    seats = two_seats()
    people = [((0.0, 0.0, 90.0, 200.0), 0.9), ((10.0, 0.0, 100.0, 200.0), 0.8)]
    faces = [(20.0, 10.0, 60.0, 50.0)]
    found = seat_observations(seats, faces=faces, people=people, phones=[], exclusive=True)
    assert (ALICE, MULTIPLE_PERSONS) in {(o.student_id, o.event_type) for o in found}


def test_seat_keys_names_every_check_of_every_seat() -> None:
    keys = seat_keys(two_seats())
    assert len(keys) == 2 * 3 + 1
    assert (None, PHONE_DETECTED) in keys
    assert (BOB, FACE_NOT_VISIBLE) in keys


# -- the watcher: ending a condition on clear evidence -------------------------------------


def writing_with_a_glance_up(
    watcher: ProctoringWatcher, evaluated: set[tuple[uuid.UUID | None, EventType]] | None
) -> list[float]:
    """Face hidden 0-20 s, visible 21-23 s (checked and clear), hidden again 24-30 s."""
    hidden = [Observation(ALICE, FACE_NOT_VISIBLE, 0.9)]
    opened_at = []
    for second in range(31):
        glancing_up = 21 <= second <= 23
        outcome = watcher.observe(
            [] if glancing_up else hidden, now=at(second), evaluated=evaluated
        )
        opened_at.extend(float(second) for _ in outcome.opened)
    return opened_at


def test_by_default_a_short_glance_up_keeps_the_face_clock_running() -> None:
    keys = {(ALICE, FACE_NOT_VISIBLE)}
    assert WatcherConfig.clear_after is None
    # The 3-second glance is inside the 5-second gap tolerance: 25 s of "hidden" from t=0.
    assert writing_with_a_glance_up(ProctoringWatcher(Durations()), keys) == [25.0]


def test_with_clear_after_a_glance_up_restarts_the_face_clock() -> None:
    keys = {(ALICE, FACE_NOT_VISIBLE)}
    watcher = ProctoringWatcher(Durations(), clear_after=2.0)
    assert writing_with_a_glance_up(watcher, keys) == []  # restarted at 24 s: not 25 s yet


def test_clear_after_needs_the_frame_to_have_checked_the_seat() -> None:
    # A frame that did not check this seat (no `evaluated`) is no evidence it cleared.
    watcher = ProctoringWatcher(Durations(), clear_after=2.0)
    assert writing_with_a_glance_up(watcher, None) == [25.0]


def test_clear_after_closes_an_open_event() -> None:
    watcher = ProctoringWatcher(Durations(phone_detected=3.0), clear_after=1.0)
    phone = [Observation(ALICE, PHONE_DETECTED, 0.7)]
    keys = {(ALICE, PHONE_DETECTED)}
    for second in range(5):
        watcher.observe(phone, now=at(second), evaluated=keys)
    assert watcher.is_open(ALICE, PHONE_DETECTED)
    watcher.observe([], now=at(5), evaluated=keys)
    outcome = watcher.observe([], now=at(6), evaluated=keys)
    assert [(c.student_id, c.ended_at) for c in outcome.closed] == [(ALICE, at(4))]


# -- object detector: minimum box sizes ----------------------------------------------------


def test_small_boxes_are_dropped_only_when_a_minimum_is_set() -> None:
    scene = SceneDetections(
        people=(
            Detection((0.0, 0.0, 30.0, 80.0), 0.9, "person"),
            Detection((0.0, 0.0, 120.0, 300.0), 0.9, "person"),
        ),
        phones=(Detection((0.0, 0.0, 8.0, 14.0), 0.5, "phone"),),
    )
    assert (ObjectDetectorConfig.min_person_size, ObjectDetectorConfig.min_phone_size) == (0.0, 0.0)
    assert scene.without_small(min_person_size=0.0, min_phone_size=0.0) == scene
    trimmed = scene.without_small(min_person_size=50.0, min_phone_size=10.0)
    assert [d.box for d in trimmed.people] == [(0.0, 0.0, 120.0, 300.0)]
    assert trimmed.phones == ()


# -- the enrollment quality gate -----------------------------------------------------------

FRONTAL = ((40.0, 60.0), (80.0, 60.0), (60.0, 80.0), (45.0, 100.0), (75.0, 100.0))


def noise_crop(seed: int = 0) -> torch.Tensor:
    generator = torch.Generator().manual_seed(seed)
    return torch.rand((3, 160, 160), generator=generator) * 255


def test_quality_reads_yaw_and_roll_from_the_landmarks() -> None:
    crop = noise_crop()
    frontal = measure_quality(crop, (0.0, 0.0, 120.0, 140.0), FRONTAL, 0.999)
    assert (frontal.yaw, frontal.roll) == (pytest.approx(0.0), pytest.approx(0.0))
    assert frontal.face_size == 120.0

    turned = ((40.0, 60.0), (80.0, 60.0), (75.0, 80.0), (45.0, 100.0), (75.0, 100.0))
    assert measure_quality(crop, (0.0, 0.0, 120.0, 140.0), turned, 0.999).yaw == pytest.approx(
        0.375
    )

    tilted = ((40.0, 60.0), (80.0, 80.0), (60.0, 80.0), (45.0, 100.0), (75.0, 100.0))
    roll = measure_quality(crop, (0.0, 0.0, 120.0, 140.0), tilted, 0.999).roll
    assert roll == pytest.approx(math.degrees(math.atan2(20, 40)))


def test_quality_sharpness_falls_when_the_crop_is_blurred() -> None:
    sharp = noise_crop()
    blurred = torch.nn.functional.avg_pool2d(sharp.unsqueeze(0), 9, stride=1, padding=4)[0]
    box = (0.0, 0.0, 120.0, 140.0)
    assert (
        measure_quality(blurred, box, FRONTAL, 0.999).sharpness
        < measure_quality(sharp, box, FRONTAL, 0.999).sharpness / 10
    )


def test_the_gate_gives_every_reason_that_applies_in_order() -> None:
    config = QualityConfig()
    good = FaceQuality(
        sharpness=config.min_sharpness * 4,
        brightness=(config.min_brightness + config.max_brightness) / 2,
        contrast=config.min_contrast * 2,
        face_size=config.min_face_size * 2,
        yaw=0.0,
        roll=0.0,
        probability=1.0,
    )
    assert judge_quality(good, config).ok

    bad = FaceQuality(
        sharpness=0.0,
        brightness=0.0,
        contrast=0.0,
        face_size=0.0,
        yaw=config.max_yaw + 1,
        roll=-(config.max_roll_degrees + 1),
        probability=0.0,
    )
    verdict = judge_quality(bad, config)
    assert verdict.reasons == (
        "too_small",
        "too_blurry",
        "too_dark",
        "low_contrast",
        "turned_away",
        "tilted",
        "unsure_face",
    )
    assert not verdict.ok
    assert set(verdict.reasons) <= set(QUALITY_ADVICE)


def test_the_quality_gate_is_off_unless_enabled() -> None:
    assert QualityConfig().enabled is False


# -- five-point alignment ------------------------------------------------------------------


@pytest.mark.parametrize("template", ["mtcnn", "arcface"])
def test_alignment_puts_each_landmark_on_its_template_point(template: str) -> None:
    target = ALIGNMENT_TEMPLATES[template]
    # Draw five bright dots where a tilted, shifted, enlarged face would have its landmarks.
    angle, scale, shift = math.radians(20), 1.6, np.array([140.0, 90.0])
    rotation = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
    landmarks = (target - 80.0) @ rotation.T * scale + shift + 80.0
    image = Image.new("RGB", (480, 400))
    draw = ImageDraw.Draw(image)
    for x, y in landmarks:
        draw.rectangle((x - 4, y - 4, x + 4, y + 4), fill=(255, 255, 255))

    crop = align_face(image, tuple((float(x), float(y)) for x, y in landmarks), target)
    assert crop.shape == (3, 160, 160)
    for x, y in target:
        assert float(crop[:, round(y), round(x)].mean()) > 200  # the dot landed on its point
