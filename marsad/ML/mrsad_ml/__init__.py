"""Inference-only face recognition and proctoring for Mrsad (spec §4.5, §4.8).

Nothing here trains a model. The training record is `senior.ipynb`, run offline in Colab.

**This module is the package's one public surface**: the backend imports from `mrsad_ml` and
nothing deeper. Behind it, two features and their layers (docs/ML_ARCHITECTURE.md):

| Package | Job |
|---|---|
| `recognition/` | who is this face: detection, embedding, decisions, K-of-T, duplicates, quality |
| `proctoring/` | what happens in each seat of an exam hall: objects, seats, checks, the watcher |
| `evaluation/` | the harness's metrics (`ML/evaluation/`), never imported by the API |
| `core/` | the shared kernel: the error types |
| `runtime/` | the composition root: `ModelLoader`, the one place models are built |

Inside a feature each layer is a folder: `config/`, `domain/`, `contracts/`, `preprocessing/`,
`rules/`, `tracking/`, `versioning/`, `pipelines/`, and `infrastructure/` (`loading/`,
`inference/`, `imaging/`), the only code that imports torch, facenet-pytorch, Ultralytics or PIL.

The model-backed names (the detectors, the embedders, the pipelines, the loader) are imported
lazily, on first use, so `import mrsad_ml` stays cheap and never pulls in torch: the API process
imports this module at startup, but only the inference workers ever build a model.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

from mrsad_ml.core.errors.ml_errors import (
    ModelUnavailableError,
    MrsadMLError,
    MultipleFacesError,
    NoFaceError,
)
from mrsad_ml.proctoring.config.durations import Durations
from mrsad_ml.proctoring.config.model_facts import PERSON_CLASS, PHONE_CLASS
from mrsad_ml.proctoring.config.object_detector_config import ObjectDetectorConfig
from mrsad_ml.proctoring.config.seat_config import SeatConfig
from mrsad_ml.proctoring.config.tracker_config import TrackerConfig
from mrsad_ml.proctoring.config.watcher_config import WatcherConfig
from mrsad_ml.proctoring.contracts.object_detector import ObjectDetector
from mrsad_ml.proctoring.domain.box_geometry import (
    Box,
    area,
    centre,
    containment,
    intersection,
    iou,
)
from mrsad_ml.proctoring.domain.event_types import (
    ALL_TYPES,
    FACE_NOT_VISIBLE,
    MULTIPLE_PERSONS,
    PHONE_DETECTED,
    EventType,
)
from mrsad_ml.proctoring.domain.observation import Observation
from mrsad_ml.proctoring.domain.tracked_person import TrackedPerson
from mrsad_ml.proctoring.domain.watcher_outcomes import EventClosed, EventOpened, FrameOutcome
from mrsad_ml.proctoring.rules.seat_anchor import seat_box_for_face
from mrsad_ml.proctoring.rules.seat_checks import seat_keys, seat_observations
from mrsad_ml.proctoring.rules.seat_conditions import observations_for_seat
from mrsad_ml.proctoring.rules.track_confirmation import confirmed_people
from mrsad_ml.proctoring.tracking.person_tracker import PersonTracker
from mrsad_ml.proctoring.tracking.proctoring_watcher import ProctoringWatcher
from mrsad_ml.proctoring.tracking.seat_map import SeatMap
from mrsad_ml.proctoring.tracking.seat_zone import SeatZone
from mrsad_ml.recognition.config.agreement_config import AgreementConfig
from mrsad_ml.recognition.config.auto_mark_config import AutoMarkConfig
from mrsad_ml.recognition.config.batch_layout_config import BatchLayoutConfig
from mrsad_ml.recognition.config.confirmation_config import ConfirmationConfig
from mrsad_ml.recognition.config.duplicate_config import DuplicateConfig
from mrsad_ml.recognition.config.embedder_config import CheckpointSource, EmbedderConfig
from mrsad_ml.recognition.config.face_detector_config import FaceDetectorConfig
from mrsad_ml.recognition.config.matching_config import DECISION_CANDIDATES, Combine, MatchingConfig
from mrsad_ml.recognition.config.model_facts import EMBEDDING_DIMENSIONS, IMAGE_SIZE
from mrsad_ml.recognition.config.quality_config import QualityConfig
from mrsad_ml.recognition.contracts.embedder import Embedder
from mrsad_ml.recognition.contracts.face_detector import FaceDetector
from mrsad_ml.recognition.contracts.matcher import Matcher
from mrsad_ml.recognition.domain.candidate import Candidate
from mrsad_ml.recognition.domain.duplicate_thresholds import DuplicateThresholds
from mrsad_ml.recognition.domain.duplicate_tiers import TIER_ORDER, DuplicateTier
from mrsad_ml.recognition.domain.face_quality import FaceQuality, QualityVerdict
from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.quality_reasons import ADVICE as QUALITY_ADVICE
from mrsad_ml.recognition.domain.sighting import Sighting
from mrsad_ml.recognition.domain.thresholds import Thresholds
from mrsad_ml.recognition.preprocessing.quality_measurements import measure as measure_quality
from mrsad_ml.recognition.rules.auto_mark_level import require_auto_mark_level
from mrsad_ml.recognition.rules.batch_consistency import consistency
from mrsad_ml.recognition.rules.duplicate_rule import duplicate_tier, most_severe
from mrsad_ml.recognition.rules.match_rule import decide
from mrsad_ml.recognition.rules.photo_agreement import require_agreement, two_best_mean
from mrsad_ml.recognition.rules.quality_rule import judge as judge_quality
from mrsad_ml.recognition.rules.student_scoring import student_score
from mrsad_ml.recognition.rules.threshold_matcher import ThresholdMatcher
from mrsad_ml.recognition.rules.twin_rule import review_confirmed_twins
from mrsad_ml.recognition.tracking.attendance_tracker import AttendanceTracker
from mrsad_ml.recognition.versioning.model_versions import derived_version
from mrsad_ml.recognition.versioning.variant_tags import alignment_tag

if TYPE_CHECKING:
    from mrsad_ml.proctoring.domain.object_detections import Detection, SceneDetections
    from mrsad_ml.proctoring.domain.scene import Scene
    from mrsad_ml.proctoring.infrastructure.inference.yolo_object_detector import YoloObjectDetector
    from mrsad_ml.proctoring.pipelines.proctoring_pipeline import ProctoringPipeline
    from mrsad_ml.recognition.config.alignment_templates import TEMPLATES as ALIGNMENT_TEMPLATES
    from mrsad_ml.recognition.domain.detected_face import DetectedFace, Landmarks
    from mrsad_ml.recognition.domain.embedded_face import EmbeddedFace
    from mrsad_ml.recognition.domain.embedder_info import EmbedderInfo
    from mrsad_ml.recognition.infrastructure.imaging.five_point_warp import align as align_face
    from mrsad_ml.recognition.infrastructure.inference.face_batching import stack as stack_faces
    from mrsad_ml.recognition.infrastructure.inference.facenet_embedder import FaceEmbedder
    from mrsad_ml.recognition.infrastructure.inference.flip_averaging_embedder import (
        FlipAveragingEmbedder,
    )
    from mrsad_ml.recognition.infrastructure.inference.mtcnn_face_detector import MtcnnFaceDetector
    from mrsad_ml.recognition.infrastructure.inference.multi_face_layout_embedder import (
        MultiFaceLayoutEmbedder,
    )
    from mrsad_ml.recognition.infrastructure.loading.vggface2_cache import vggface2_cache_path
    from mrsad_ml.recognition.infrastructure.loading.weights_fingerprint import file_sha256
    from mrsad_ml.recognition.pipelines.recognition_pipeline import RecognitionPipeline
    from mrsad_ml.runtime.model_loader import ModelLoader

#: Public name -> (module, attribute) for everything that needs torch, PIL, numpy or Ultralytics.
_LAZY: dict[str, tuple[str, str]] = {
    "ALIGNMENT_TEMPLATES": ("mrsad_ml.recognition.config.alignment_templates", "TEMPLATES"),
    "align_face": ("mrsad_ml.recognition.infrastructure.imaging.five_point_warp", "align"),
    "FlipAveragingEmbedder": (
        "mrsad_ml.recognition.infrastructure.inference.flip_averaging_embedder",
        "FlipAveragingEmbedder",
    ),
    "DetectedFace": ("mrsad_ml.recognition.domain.detected_face", "DetectedFace"),
    "Landmarks": ("mrsad_ml.recognition.domain.detected_face", "Landmarks"),
    "MtcnnFaceDetector": (
        "mrsad_ml.recognition.infrastructure.inference.mtcnn_face_detector",
        "MtcnnFaceDetector",
    ),
    "stack_faces": ("mrsad_ml.recognition.infrastructure.inference.face_batching", "stack"),
    "MultiFaceLayoutEmbedder": (
        "mrsad_ml.recognition.infrastructure.inference.multi_face_layout_embedder",
        "MultiFaceLayoutEmbedder",
    ),
    "Detection": ("mrsad_ml.proctoring.domain.object_detections", "Detection"),
    "SceneDetections": ("mrsad_ml.proctoring.domain.object_detections", "SceneDetections"),
    "YoloObjectDetector": (
        "mrsad_ml.proctoring.infrastructure.inference.yolo_object_detector",
        "YoloObjectDetector",
    ),
    "EmbedderInfo": ("mrsad_ml.recognition.domain.embedder_info", "EmbedderInfo"),
    "FaceEmbedder": (
        "mrsad_ml.recognition.infrastructure.inference.facenet_embedder",
        "FaceEmbedder",
    ),
    "file_sha256": (
        "mrsad_ml.recognition.infrastructure.loading.weights_fingerprint",
        "file_sha256",
    ),
    "vggface2_cache_path": (
        "mrsad_ml.recognition.infrastructure.loading.vggface2_cache",
        "vggface2_cache_path",
    ),
    "ModelLoader": ("mrsad_ml.runtime.model_loader", "ModelLoader"),
    "ProctoringPipeline": (
        "mrsad_ml.proctoring.pipelines.proctoring_pipeline",
        "ProctoringPipeline",
    ),
    "Scene": ("mrsad_ml.proctoring.domain.scene", "Scene"),
    "EmbeddedFace": ("mrsad_ml.recognition.domain.embedded_face", "EmbeddedFace"),
    "RecognitionPipeline": (
        "mrsad_ml.recognition.pipelines.recognition_pipeline",
        "RecognitionPipeline",
    ),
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
    "DECISION_CANDIDATES",
    "EMBEDDING_DIMENSIONS",
    "FACE_NOT_VISIBLE",
    "IMAGE_SIZE",
    "MULTIPLE_PERSONS",
    "PERSON_CLASS",
    "PHONE_CLASS",
    "PHONE_DETECTED",
    "QUALITY_ADVICE",
    "TIER_ORDER",
    "AgreementConfig",
    "AttendanceTracker",
    "AutoMarkConfig",
    "BatchLayoutConfig",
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
    "MultiFaceLayoutEmbedder",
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
    "alignment_tag",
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
    "require_agreement",
    "require_auto_mark_level",
    "review_confirmed_twins",
    "seat_box_for_face",
    "seat_keys",
    "seat_observations",
    "stack_faces",
    "student_score",
    "two_best_mean",
    "vggface2_cache_path",
]

__version__ = "0.1.0"
