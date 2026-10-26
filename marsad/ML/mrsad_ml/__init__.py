"""Inference-only face recognition and proctoring for Mrsad (spec §4.5, §4.8).

Nothing here trains a model. The training record is `senior.ipynb`, run offline in Colab.

**This module is the package's one public surface**: the backend imports from `mrsad_ml` and
nothing deeper. The layers behind it, each with one job:

| Layer          | Job                                                                       |
|----------------|---------------------------------------------------------------------------|
| `config/`      | every threshold, duration and model name, as typed settings              |
| `protocols.py` | the four roles a model plays: FaceDetector, Embedder, Matcher, ObjectDetector |
| `detection/`   | faces (MTCNN) and people/phones (YOLO) in a frame                         |
| `embedding/`   | the 512-d face model and the `model_version` that names its vectors       |
| `matching/`    | scores to accept/review/reject; decisions to a mark (K-of-T)              |
| `proctoring/`  | seat zones, the person tracker, the per-seat checks, the rules, the watcher |
| `pipelines/`   | recognition and proctoring, composing the pieces and nothing else         |
| `loader.py`    | the one place models are loaded: lazily, once each, logged                 |
| `evaluation/`  | verification and roster metrics, used by `ML/evaluation/`                 |

The model-backed names (the detectors, the embedder, the pipelines, the loader) are imported
lazily, on first use, so `import mrsad_ml` stays cheap and never pulls in torch: the API process
imports this module at startup, but only the inference workers ever build a model.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

from mrsad_ml.config import (
    EMBEDDING_DIMENSIONS,
    IMAGE_SIZE,
    PERSON_CLASS,
    PHONE_CLASS,
    CheckpointSource,
    Combine,
    ConfirmationConfig,
    DuplicateConfig,
    Durations,
    EmbedderConfig,
    FaceDetectorConfig,
    MatchingConfig,
    ObjectDetectorConfig,
    QualityConfig,
    SeatConfig,
    TrackerConfig,
    WatcherConfig,
)
from mrsad_ml.embedding.versions import derived_version
from mrsad_ml.errors import ModelUnavailableError, MrsadMLError, MultipleFacesError, NoFaceError
from mrsad_ml.matching.confirmation import AttendanceTracker, Sighting
from mrsad_ml.matching.decision import (
    Candidate,
    MatchDecision,
    ThresholdMatcher,
    Thresholds,
    consistency,
    decide,
    review_confirmed_twins,
)
from mrsad_ml.matching.duplicates import (
    TIER_ORDER,
    DuplicateThresholds,
    DuplicateTier,
    duplicate_tier,
    most_severe,
)
from mrsad_ml.matching.scoring import student_score
from mrsad_ml.proctoring.checks import seat_box_for_face, seat_keys, seat_observations
from mrsad_ml.proctoring.events import (
    ALL_TYPES,
    FACE_NOT_VISIBLE,
    MULTIPLE_PERSONS,
    PHONE_DETECTED,
    EventType,
)
from mrsad_ml.proctoring.geometry import Box, area, centre, containment, intersection, iou
from mrsad_ml.proctoring.rules import Observation, observations_for_seat
from mrsad_ml.proctoring.seats import SeatMap, SeatZone
from mrsad_ml.proctoring.tracker import PersonTracker, TrackedPerson, confirmed_people
from mrsad_ml.proctoring.watcher import EventClosed, EventOpened, FrameOutcome, ProctoringWatcher
from mrsad_ml.protocols import Embedder, FaceDetector, Matcher, ObjectDetector
from mrsad_ml.quality.checks import ADVICE as QUALITY_ADVICE
from mrsad_ml.quality.checks import FaceQuality, QualityVerdict
from mrsad_ml.quality.checks import judge as judge_quality
from mrsad_ml.quality.checks import measure as measure_quality

if TYPE_CHECKING:
    from mrsad_ml.alignment.similarity import TEMPLATES as ALIGNMENT_TEMPLATES
    from mrsad_ml.alignment.similarity import align as align_face
    from mrsad_ml.detection.faces import DetectedFace, Landmarks, MtcnnFaceDetector
    from mrsad_ml.detection.faces import stack as stack_faces
    from mrsad_ml.detection.objects import Detection, SceneDetections, YoloObjectDetector
    from mrsad_ml.embedding.facenet import (
        EmbedderInfo,
        FaceEmbedder,
        file_sha256,
        vggface2_cache_path,
    )
    from mrsad_ml.embedding.tta import FlipAveragingEmbedder
    from mrsad_ml.loader import ModelLoader
    from mrsad_ml.pipelines.proctoring import ProctoringPipeline, Scene
    from mrsad_ml.pipelines.recognition import EmbeddedFace, RecognitionPipeline

#: Public name -> (module, attribute) for everything that needs torch, PIL, numpy or Ultralytics.
_LAZY: dict[str, tuple[str, str]] = {
    "ALIGNMENT_TEMPLATES": ("mrsad_ml.alignment.similarity", "TEMPLATES"),
    "align_face": ("mrsad_ml.alignment.similarity", "align"),
    "FlipAveragingEmbedder": ("mrsad_ml.embedding.tta", "FlipAveragingEmbedder"),
    "DetectedFace": ("mrsad_ml.detection.faces", "DetectedFace"),
    "Landmarks": ("mrsad_ml.detection.faces", "Landmarks"),
    "MtcnnFaceDetector": ("mrsad_ml.detection.faces", "MtcnnFaceDetector"),
    "stack_faces": ("mrsad_ml.detection.faces", "stack"),
    "Detection": ("mrsad_ml.detection.objects", "Detection"),
    "SceneDetections": ("mrsad_ml.detection.objects", "SceneDetections"),
    "YoloObjectDetector": ("mrsad_ml.detection.objects", "YoloObjectDetector"),
    "EmbedderInfo": ("mrsad_ml.embedding.facenet", "EmbedderInfo"),
    "FaceEmbedder": ("mrsad_ml.embedding.facenet", "FaceEmbedder"),
    "file_sha256": ("mrsad_ml.embedding.facenet", "file_sha256"),
    "vggface2_cache_path": ("mrsad_ml.embedding.facenet", "vggface2_cache_path"),
    "ModelLoader": ("mrsad_ml.loader", "ModelLoader"),
    "ProctoringPipeline": ("mrsad_ml.pipelines.proctoring", "ProctoringPipeline"),
    "Scene": ("mrsad_ml.pipelines.proctoring", "Scene"),
    "EmbeddedFace": ("mrsad_ml.pipelines.recognition", "EmbeddedFace"),
    "RecognitionPipeline": ("mrsad_ml.pipelines.recognition", "RecognitionPipeline"),
}


def __getattr__(name: str) -> object:
    """Resolve a model-backed public name on first use (PEP 562)."""
    try:
        module, attribute = _LAZY[name]
    except KeyError:
        raise AttributeError(f"module 'mrsad_ml' has no attribute {name!r}") from None
    return getattr(importlib.import_module(module), attribute)


__all__ = [
    "ALIGNMENT_TEMPLATES",
    "ALL_TYPES",
    "EMBEDDING_DIMENSIONS",
    "FACE_NOT_VISIBLE",
    "IMAGE_SIZE",
    "MULTIPLE_PERSONS",
    "PERSON_CLASS",
    "PHONE_CLASS",
    "PHONE_DETECTED",
    "QUALITY_ADVICE",
    "TIER_ORDER",
    "AttendanceTracker",
    "Box",
    "Candidate",
    "CheckpointSource",
    "Combine",
    "ConfirmationConfig",
    "DetectedFace",
    "Detection",
    "DuplicateConfig",
    "DuplicateThresholds",
    "DuplicateTier",
    "Durations",
    "EmbeddedFace",
    "Embedder",
    "EmbedderConfig",
    "EmbedderInfo",
    "EventClosed",
    "EventOpened",
    "EventType",
    "FaceDetector",
    "FaceDetectorConfig",
    "FaceEmbedder",
    "FaceQuality",
    "FlipAveragingEmbedder",
    "FrameOutcome",
    "Landmarks",
    "MatchDecision",
    "Matcher",
    "MatchingConfig",
    "ModelLoader",
    "ModelUnavailableError",
    "MrsadMLError",
    "MtcnnFaceDetector",
    "MultipleFacesError",
    "NoFaceError",
    "ObjectDetector",
    "ObjectDetectorConfig",
    "Observation",
    "PersonTracker",
    "ProctoringPipeline",
    "ProctoringWatcher",
    "QualityConfig",
    "QualityVerdict",
    "RecognitionPipeline",
    "Scene",
    "SceneDetections",
    "SeatConfig",
    "SeatMap",
    "SeatZone",
    "Sighting",
    "ThresholdMatcher",
    "Thresholds",
    "TrackedPerson",
    "TrackerConfig",
    "WatcherConfig",
    "YoloObjectDetector",
    "__version__",
    "align_face",
    "area",
    "centre",
    "confirmed_people",
    "consistency",
    "containment",
    "decide",
    "derived_version",
    "duplicate_tier",
    "file_sha256",
    "intersection",
    "iou",
    "judge_quality",
    "measure_quality",
    "most_severe",
    "observations_for_seat",
    "review_confirmed_twins",
    "seat_box_for_face",
    "seat_keys",
    "seat_observations",
    "stack_faces",
    "student_score",
    "vggface2_cache_path",
]

__version__ = "0.1.0"
