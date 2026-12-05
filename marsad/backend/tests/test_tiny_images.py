"""A photo or frame too small for MTCNN to search has no face; it is never an error (2026-11-30).

facenet-pytorch's MTCNN raises ValueError (torch.cat of an empty list) on an image whose shorter
side is under min_face_size (40 px by default), because its image pyramid has no scale. Before the
guard in MtcnnFaceDetector, a tiny enrollment photo was an unhandled 500 instead of "No face was
detected", and a tiny camera frame closed the attendance or exam camera socket.
"""

import io
from typing import Any

import pytest
import torch
from facenet_pytorch import MTCNN
from mrsad_ml import (
    EmbedderInfo,
    MtcnnFaceDetector,
    ProctoringPipeline,
    RecognitionPipeline,
    SceneDetections,
    has_search_scale,
)
from PIL import Image

from app.features.enrollment.services.enrollment_service import PhotoProblem, _check_photos
from app.features.inference import ModelInfo, PhotoFaces, SceneResult, WorkerConfig
from app.features.inference import pool as inference

TOO_SMALL = [(1, 1), (32, 37), (39, 39), (39, 640), (640, 39)]
LARGE_ENOUGH = [(40, 40), (40, 640), (640, 40), (640, 480)]


class CountingMtcnn:
    """Stands in for facenet-pytorch's MTCNN: finds nobody, and counts the searches."""

    def __init__(self) -> None:
        self.searches = 0

    def detect(self, image: Image.Image, landmarks: bool = False) -> Any:
        self.searches += 1
        return None, [None], None


class CountingEmbedder:
    info = EmbedderInfo(source="vggface2", model_version="a" * 64, dimensions=512)

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, crops: torch.Tensor) -> torch.Tensor:
        self.calls += 1
        return torch.zeros((crops.shape[0], 512))


class NoObjects:
    def detect(self, image: Image.Image) -> SceneDetections:
        return SceneDetections(people=(), phones=())


class TinyImageModels:
    """The worker's models: the real MTCNN, with the embedder and YOLO stood in."""

    def __init__(self) -> None:
        self.embedder = CountingEmbedder()
        self.pipeline = RecognitionPipeline(MtcnnFaceDetector(), self.embedder)  # type: ignore[arg-type]

    def recognition(self) -> RecognitionPipeline:
        return self.pipeline

    def proctoring(self) -> ProctoringPipeline:
        return ProctoringPipeline(self.pipeline, NoObjects())  # type: ignore[arg-type]


def encoded(shape: tuple[int, int], kind: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", shape, (120, 120, 120)).save(buffer, format=kind)
    return buffer.getvalue()


def test_an_image_under_the_minimum_is_not_searched_and_has_no_face() -> None:
    detector = MtcnnFaceDetector()
    for shape in TOO_SMALL:
        mtcnn = CountingMtcnn()
        detector._mtcnn = mtcnn  # type: ignore[assignment]
        assert detector.detect(Image.new("RGB", shape)) == []
        assert mtcnn.searches == 0, shape
    for shape in LARGE_ENOUGH:
        mtcnn = CountingMtcnn()
        detector._mtcnn = mtcnn  # type: ignore[assignment]
        assert detector.detect(Image.new("RGB", shape)) == []
        assert mtcnn.searches == 1, shape


def test_the_real_detector_finds_nobody_in_a_tiny_image_instead_of_raising() -> None:
    detector = MtcnnFaceDetector()
    for shape in TOO_SMALL + LARGE_ENOUGH:
        assert detector.detect(Image.new("RGB", shape, (90, 90, 90))) == [], shape


@pytest.mark.parametrize("min_face_size", [20, 30, 40, 47, 94])
def test_the_guard_stops_exactly_where_the_library_would_raise(min_face_size: int) -> None:
    """47 and 94 are minimums where even a side equal to the minimum has no scale (float)."""
    mtcnn = MTCNN(min_face_size=min_face_size, keep_all=True, device=torch.device("cpu"))
    for side in (min_face_size - 1, min_face_size, min_face_size + 1):
        for shape in ((side, side + 7), (side + 7, side)):
            image = Image.new("RGB", shape, (128, 128, 128))
            if has_search_scale(*shape, min_face_size):
                mtcnn.detect(image, landmarks=True)
            else:
                with pytest.raises(ValueError, match="non-empty list of Tensors"):
                    mtcnn.detect(image, landmarks=True)


def test_the_boundary_at_the_default_minimum_and_the_float_cases() -> None:
    assert has_search_scale(40, 40, 40)
    assert not has_search_scale(39, 640, 40)
    assert not has_search_scale(640, 39, 40)
    assert not has_search_scale(0, 0, 40)
    assert not has_search_scale(47, 54, 47)
    assert has_search_scale(48, 54, 47)


def test_the_worker_answers_no_face_for_a_tiny_photo_and_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = TinyImageModels()
    config = WorkerConfig(
        checkpoint_path=None,
        source="vggface2",
        margin=20,
        min_face_size=40,
        min_probability=0.95,
        torch_threads=1,
    )
    state = inference._WorkerState(
        models=models,  # type: ignore[arg-type]
        info=ModelInfo("vggface2", "a" * 64, 512),
        config=config,
    )
    monkeypatch.setattr(inference, "_STATE", state)

    photos = inference._embed_photos([encoded((32, 37), "JPEG"), encoded((1, 1), "PNG")])
    assert photos == [PhotoFaces(faces=()), PhotoFaces(faces=())]
    assert _check_photos(photos) == [
        PhotoProblem(0, "no_face_detected", "No face was detected in this photo"),
        PhotoProblem(1, "no_face_detected", "No face was detected in this photo"),
    ]
    for embed_faces in (True, False):
        scene = inference._detect_scene(encoded((32, 37), "JPEG"), embed_faces=embed_faces)
        assert scene == SceneResult(faces=(), people=(), phones=())
    assert models.embedder.calls == 0
