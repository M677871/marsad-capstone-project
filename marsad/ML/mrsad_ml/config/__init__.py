"""Every tunable number in `mrsad_ml`, as typed settings with their calibrated defaults.

No other module in the package holds a threshold, a duration or a model name of its own: they all
take their defaults from here, so one file says what the pipelines are tuned to, and a change is
one edit that `git diff` shows in one place.

The backend reads its own environment (`backend/app/core/config.py`, `.env`) and builds these
objects from it; a value set there wins. The defaults below are the calibrated ones:

* face detection, embedding and matching: docs/ML_EVALUATION.md (Phase 5) and
  docs/ML_PIPELINE.md;
* proctoring durations and seat geometry: Phase 8 (docs/ARCHITECTURE.md §8).

Model facts that are not settings (the embedding size, the input size, COCO's class ids) are
plain constants here too, so nothing downstream repeats them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from mrsad_ml.proctoring.events import FACE_NOT_VISIBLE, MULTIPLE_PERSONS, PHONE_DETECTED, EventType

# ---- model facts ---------------------------------------------------------------------------
#: InceptionResnetV1's embedding size.
EMBEDDING_DIMENSIONS = 512
#: The face crop the embedder takes, in pixels (square).
IMAGE_SIZE = 160
#: COCO class ids the stock YOLO weights use.
PERSON_CLASS = 0
PHONE_CLASS = 67

CheckpointSource = Literal["finetuned", "vggface2"]
#: How a student's enrollment vectors become one score (matching/scoring.py).
Combine = Literal["max", "mean", "centroid"]


# ---- recognition ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FaceDetectorConfig:
    """MTCNN, calibrated by the Phase 5 aligned evaluation (docs/ML_EVALUATION.md)."""

    #: Pixels of context around the detected box, scaled to the crop.
    margin: int = 20
    #: Faces smaller than this (in pixels, either side) are ignored.
    min_face_size: int = 40
    #: Detections below this probability are ignored.
    min_probability: float = 0.95


@dataclass(frozen=True)
class EmbedderConfig:
    """Which face model runs (D-ML-7: stock VGGFace2) and how many CPU threads it gets."""

    source: CheckpointSource = "vggface2"
    #: Only for `source="finetuned"`: the team's checkpoint file.
    checkpoint_path: str | None = None
    #: None lets torch decide.
    torch_threads: int | None = None


@dataclass(frozen=True)
class MatchingConfig:
    """Similarity to accept / review / reject (matching/decision.py), and how a student's several
    enrollment photos become one score (matching/scoring.py). The backend's MATCH_* settings
    carry the same defaults (a test pins them together); the measurements behind them are in
    docs/ML_PIPELINE.md, R-THRESH and R-COMBINE."""

    #: At or above, and clear of the runner-up by `margin`: marked automatically (K-of-T).
    accept: float = 0.47
    #: At or above: offered to the instructor as a suggestion, never marked on its own.
    review: float = 0.39
    margin: float = 0.05
    combine: Combine = "max"


@dataclass(frozen=True)
class DuplicateConfig:
    """One face, one identity at enrollment (matching/duplicates.py), and the twin rule in
    attendance (matching/decision.py, `review_confirmed_twins`). The backend's
    DUPLICATE_SAME_IMAGE_SIMILARITY and TWIN_REVIEW_MARGIN carry the same defaults (a test pins
    them together). Tiers 2 and 3 reuse `MatchingConfig.accept` and `.review`."""

    #: At or above: the same photograph (or a copy of it) — blocked, with no override.
    same_image_similarity: float = 0.97
    #: Tier 2 ("likely the same person") and tier 3 ("possible match"). None reuses the matcher's
    #: MATCH_ACCEPT and MATCH_REVIEW, as specified; those were tuned for one face against a
    #: 30-student roster, and against a whole university they flag far more different people
    #: (docs/ARCHITECTURE.md §5.9 has the measurements), so the team sets these on purpose.
    likely_similarity: float | None = None
    possible_similarity: float | None = None
    #: A confirmed-distinct pair leading by less than this goes to review. 0 turns it off.
    twin_review_margin: float = 0.10


@dataclass(frozen=True)
class ConfirmationConfig:
    """K-of-T: how many accepts, inside how long a window, before a student is marked present."""

    confirm_k: int = 3
    window_seconds: float = 10.0


@dataclass(frozen=True)
class QualityConfig:
    """The enrollment photo gate (quality/checks.py): refuse a photo, with a reason, when it is
    too poor to stand for a student all semester.

    Calibrated on the benchmark's LFW photographs (docs/ML_PIPELINE.md, R-QUALITY): each bound
    sits below the 0.5th percentile of ordinary photos (above the 99.5th for upper bounds) and
    beyond most of the matching synthetic degradation. It refuses 0.33% of ordinary photos and
    catches 87-100% of blurred, dark, overexposed, washed-out, small and tilted ones. Off unless
    enabled (the backend's ENROLL_QUALITY_GATE): LFW is press photography, not the enrollment
    camera, so the team turns it on after a look at their own captures."""

    enabled: bool = False
    #: Shorter side of the detected face, in the photo's pixels (ordinary: 0.5th pct 75).
    min_face_size: float = 60.0
    #: Variance of the Laplacian of the grey 160x160 crop (ordinary 7.0; blurred, 95th pct 2.4).
    min_sharpness: float = 4.0
    #: Mean grey level of the crop, 0-255 (ordinary 68-173; dark, 95th pct 30; overexposed 214).
    min_brightness: float = 45.0
    max_brightness: float = 190.0
    #: Standard deviation of the grey crop (ordinary 26.5; dark 13 and washed out 16, 95th pct).
    min_contrast: float = 18.0
    #: Nose offset from the eyes' midpoint, as a fraction of the distance between the eyes
    #: (ordinary, 99.5th pct 0.44).
    max_yaw: float = 0.6
    #: Angle of the line through the eyes (ordinary, 99.5th pct 17; tilted 35, 5th pct 28).
    max_roll_degrees: float = 25.0
    #: MTCNN's own confidence (ordinary, 0.5th pct 0.993; detection itself stops at 0.95).
    min_probability: float = 0.98


# ---- proctoring ----------------------------------------------------------------------------
@dataclass(frozen=True)
class ObjectDetectorConfig:
    """Stock YOLO11n (D-ML-4), nothing fine-tuned."""

    weights: str = "yolo11n.pt"
    image_size: int = 640
    person_confidence: float = 0.35
    #: Phones are small, often half-hidden, and the cost of missing one is higher than the cost
    #: of showing an instructor something that turns out to be a calculator.
    phone_confidence: float = 0.25
    #: Boxes whose shorter side is below this many pixels are dropped (0 keeps everything). An
    #: option, off: no labelled footage has shown what it is worth (docs/ML_PIPELINE.md, P-SIZE).
    min_person_size: float = 0.0
    min_phone_size: float = 0.0


@dataclass(frozen=True)
class Durations:
    """How long each condition must hold before it is worth telling anyone."""

    #: Long by default: writing means looking down.
    face_not_visible: float = 25.0
    multiple_persons: float = 6.0
    phone_detected: float = 3.0
    #: After an event closes, the same student and type stay quiet for this long.
    cooldown: float = 60.0

    def for_type(self, event_type: EventType) -> float:
        return {
            FACE_NOT_VISIBLE: self.face_not_visible,
            MULTIPLE_PERSONS: self.multiple_persons,
            PHONE_DETECTED: self.phone_detected,
        }[event_type]


@dataclass(frozen=True)
class WatcherConfig:
    #: A gap longer than this means the condition stopped rather than a frame being dropped.
    #: At 2-7 fps a two-second gap is ordinary; five seconds is not.
    gap_tolerance: float = 5.0
    #: An option, off (None): end a condition once its seat has been checked and found clear for
    #: this many seconds, even inside `gap_tolerance`. Without it, a student who looks up for
    #: less than `gap_tolerance` keeps the "face not visible" clock running. P-CLEAR in
    #: docs/ML_PIPELINE.md; needs labelled footage before it is turned on.
    clear_after: float | None = None


@dataclass(frozen=True)
class SeatConfig:
    """Seat-zone geometry (decision D1)."""

    #: How much of a person (or phone) box must fall inside a zone before it counts as "in" it.
    overlap: float = 0.35
    #: How strongly a new observation moves the zone. Low, because a seat does not wander.
    smoothing: float = 0.25
    #: How much of a face box must lie inside a person box for the face to be that person's.
    face_in_person: float = 0.5
    #: An option, off: count each person box in the one seat it overlaps most, instead of in
    #: every seat it overlaps enough, so a student leaning towards a neighbour is not a second
    #: person in the neighbour's seat. P-SEAT in docs/ML_PIPELINE.md.
    exclusive: bool = False


@dataclass(frozen=True)
class TrackerConfig:
    """The IoU person tracker."""

    iou_threshold: float = 0.3
    #: Frames a track survives without a matching box.
    max_misses: int = 5
    #: An option, off (1): a person counts in the seat checks only once their track has been
    #: matched in this many frames, so a one-frame false detection never counts. P-TRACK.
    min_hits: int = 1
