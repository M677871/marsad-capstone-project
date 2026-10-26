"""The layered mrsad_ml package (docs/ML_PIPELINE.md): config, matcher, per-seat checks, pipelines.

No model is loaded here except in the one test marked `model`. The pipelines are exercised with
small fakes that satisfy the package's protocols, which is the point of having protocols.
"""

import uuid
from datetime import UTC, datetime

import pytest
import torch
from mrsad_ml import (
    FACE_NOT_VISIBLE,
    MULTIPLE_PERSONS,
    PHONE_DETECTED,
    AttendanceTracker,
    Candidate,
    ConfirmationConfig,
    DetectedFace,
    Detection,
    Durations,
    EmbedderConfig,
    EmbedderInfo,
    FaceDetectorConfig,
    ModelLoader,
    ModelUnavailableError,
    ObjectDetectorConfig,
    Observation,
    PersonTracker,
    ProctoringPipeline,
    ProctoringWatcher,
    RecognitionPipeline,
    SceneDetections,
    SeatConfig,
    SeatMap,
    ThresholdMatcher,
    Thresholds,
    TrackerConfig,
    WatcherConfig,
    decide,
    seat_box_for_face,
    seat_observations,
    vggface2_cache_path,
)

NOW = datetime(2026, 10, 14, 9, 0, tzinfo=UTC)
THRESHOLDS = Thresholds(accept=0.47, review=0.39, margin=0.05)
SEAT = (100.0, 100.0, 300.0, 400.0)
FACE_IN_SEAT = (160.0, 120.0, 240.0, 200.0)


# --------------------------------------------------------------------------------------------
# config: one place for every default, and the classes really use it
# --------------------------------------------------------------------------------------------
def test_the_calibrated_defaults_are_the_ones_in_config() -> None:
    assert FaceDetectorConfig() == FaceDetectorConfig(
        margin=20, min_face_size=40, min_probability=0.95
    )
    assert EmbedderConfig().source == "vggface2"
    assert ObjectDetectorConfig() == ObjectDetectorConfig(
        weights="yolo11n.pt", image_size=640, person_confidence=0.35, phone_confidence=0.25
    )
    assert ConfirmationConfig() == ConfirmationConfig(confirm_k=3, window_seconds=10.0)
    assert Durations() == Durations(
        face_not_visible=25.0, multiple_persons=6.0, phone_detected=3.0, cooldown=60.0
    )
    assert SeatConfig() == SeatConfig(overlap=0.35, smoothing=0.25, face_in_person=0.5)


def test_the_logic_classes_take_their_defaults_from_config() -> None:
    tracker = AttendanceTracker(THRESHOLDS)
    assert tracker.confirm_k == ConfirmationConfig().confirm_k
    assert tracker.window.total_seconds() == ConfirmationConfig().window_seconds
    seats = SeatMap(camera_id="front")
    assert (seats.overlap_threshold, seats.smoothing) == (
        SeatConfig().overlap,
        SeatConfig().smoothing,
    )
    people = PersonTracker()
    assert (people.iou_threshold, people.max_misses) == (
        TrackerConfig().iou_threshold,
        TrackerConfig().max_misses,
    )
    watcher = ProctoringWatcher()
    assert watcher.gap_tolerance.total_seconds() == WatcherConfig().gap_tolerance
    assert watcher.durations == Durations()


# --------------------------------------------------------------------------------------------
# the matcher protocol
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "scores",
    [
        [0.80, 0.30],  # accept
        [0.80, 0.78],  # high but ambiguous: review
        [0.42],  # review
        [0.20, 0.10],  # reject
        [],  # nobody enrolled
    ],
)
def test_the_threshold_matcher_is_decide_with_its_thresholds_bound(scores: list[float]) -> None:
    candidates = [Candidate(uuid.uuid4(), score) for score in scores]
    assert ThresholdMatcher(THRESHOLDS).decide(candidates) == decide(candidates, THRESHOLDS)


# --------------------------------------------------------------------------------------------
# the per-seat checks (moved out of the backend's _watch_seats)
# --------------------------------------------------------------------------------------------
def _one_seat() -> tuple[SeatMap, uuid.UUID]:
    seats = SeatMap(camera_id="front")
    student = uuid.uuid4()
    seats.anchor(student, SEAT, now=NOW)
    return seats, student


def test_a_seated_student_with_a_visible_face_raises_nothing() -> None:
    seats, _ = _one_seat()
    assert seat_observations(seats, faces=[FACE_IN_SEAT], people=[(SEAT, 0.9)], phones=[]) == []


def test_a_seated_person_with_no_face_inside_is_face_not_visible() -> None:
    seats, student = _one_seat()
    found = seat_observations(seats, faces=[], people=[(SEAT, 0.9)], phones=[])
    assert found == [Observation(student, FACE_NOT_VISIBLE, 0.9)]


def test_two_people_in_one_seat_is_multiple_persons() -> None:
    seats, student = _one_seat()
    leaning_in = (150.0, 120.0, 330.0, 420.0)
    found = seat_observations(
        seats, faces=[FACE_IN_SEAT], people=[(SEAT, 0.9), (leaning_in, 0.8)], phones=[]
    )
    assert found == [Observation(student, MULTIPLE_PERSONS, 0.9)]


def test_a_phone_in_the_seat_is_reported_with_its_own_confidence() -> None:
    seats, student = _one_seat()
    phone = (200.0, 300.0, 240.0, 360.0)
    found = seat_observations(
        seats, faces=[FACE_IN_SEAT], people=[(SEAT, 0.9)], phones=[(phone, 0.7)]
    )
    assert found == [Observation(student, PHONE_DETECTED, 0.7)]


def test_a_phone_in_no_seat_is_still_reported_with_no_student() -> None:
    seats, _ = _one_seat()
    phone = (600.0, 300.0, 640.0, 360.0)
    found = seat_observations(
        seats, faces=[FACE_IN_SEAT], people=[(SEAT, 0.9)], phones=[(phone, 0.6)]
    )
    assert found == [Observation(None, PHONE_DETECTED, 0.6, phone)]


def test_an_empty_seat_raises_nothing() -> None:
    seats, _ = _one_seat()
    assert seat_observations(seats, faces=[], people=[], phones=[]) == []


def test_the_seat_box_for_a_face_is_the_person_holding_most_of_it() -> None:
    near = (140.0, 100.0, 320.0, 420.0)
    far = (500.0, 100.0, 700.0, 420.0)
    assert seat_box_for_face(FACE_IN_SEAT, [(far, 0.9), (near, 0.8)]) == near
    assert seat_box_for_face(FACE_IN_SEAT, [(far, 0.9)]) is None


# --------------------------------------------------------------------------------------------
# the pipelines, with fakes that satisfy the protocols
# --------------------------------------------------------------------------------------------
class FakeDetector:
    def __init__(self, faces: list[DetectedFace]) -> None:
        self.faces = faces

    def detect(self, image: object) -> list[DetectedFace]:
        return self.faces


class FakeEmbedder:
    info = EmbedderInfo(source="vggface2", model_version="f" * 64)

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, crops: torch.Tensor) -> torch.Tensor:
        self.calls += 1
        rows = torch.zeros((crops.shape[0], 512))
        rows[:, 0] = 1.0
        return rows


class FakeObjects:
    def detect(self, image: object) -> SceneDetections:
        return SceneDetections(
            people=(Detection(SEAT, 0.9, "person"),),
            phones=(Detection((1.0, 2.0, 3.0, 4.0), 0.3, "phone"),),
        )


def _face(probability: float) -> DetectedFace:
    return DetectedFace(
        box=FACE_IN_SEAT,
        probability=probability,
        crop=torch.zeros((3, 160, 160)),
        landmarks=((1.0, 2.0),) * 5,
    )


def test_the_recognition_pipeline_detects_then_embeds_in_one_batch() -> None:
    embedder = FakeEmbedder()
    pipeline = RecognitionPipeline(FakeDetector([_face(0.99), _face(0.97)]), embedder)
    faces = pipeline.faces(object())  # type: ignore[arg-type]
    assert [face.probability for face in faces] == [0.99, 0.97]
    assert all(len(face.embedding) == 512 and face.embedding[0] == 1.0 for face in faces)
    assert faces[0].landmarks == ((1.0, 2.0),) * 5
    assert embedder.calls == 1
    assert pipeline.info.model_version == "f" * 64


def test_detection_only_skips_the_embedder() -> None:
    embedder = FakeEmbedder()
    faces = RecognitionPipeline(FakeDetector([_face(0.99)]), embedder).faces(object(), embed=False)  # type: ignore[arg-type]
    assert faces[0].embedding == ()
    assert embedder.calls == 0


def test_no_face_means_no_vector_and_no_embedding_call() -> None:
    embedder = FakeEmbedder()
    assert RecognitionPipeline(FakeDetector([]), embedder).faces(object()) == []  # type: ignore[arg-type]
    assert embedder.calls == 0


def test_the_proctoring_pipeline_returns_faces_people_and_phones_together() -> None:
    recognition = RecognitionPipeline(FakeDetector([_face(0.99)]), FakeEmbedder())
    scene = ProctoringPipeline(recognition, FakeObjects()).scene(object(), embed_faces=False)  # type: ignore[arg-type]
    assert len(scene.faces) == 1
    assert scene.faces[0].embedding == ()
    assert [p.box for p in scene.people] == [SEAT]
    assert [p.confidence for p in scene.phones] == [0.3]


# --------------------------------------------------------------------------------------------
# the loader
# --------------------------------------------------------------------------------------------
def test_a_fine_tuned_checkpoint_with_no_path_is_refused_before_anything_loads() -> None:
    loader = ModelLoader(embedder=EmbedderConfig(source="finetuned", checkpoint_path=None))
    with pytest.raises(ModelUnavailableError, match="FACE_CHECKPOINT_PATH is not set"):
        loader.recognition()


@pytest.mark.model
@pytest.mark.skipif(vggface2_cache_path() is None, reason="stock VGGFace2 weights are not cached")
def test_the_loader_builds_each_model_once_and_keeps_it() -> None:
    loader = ModelLoader(embedder=EmbedderConfig(torch_threads=2))
    first = loader.recognition()
    assert loader.recognition() is first
    assert loader.embedder() is first.embedder
    assert loader.face_detector() is first.detector
    assert len(first.info.model_version) == 64
