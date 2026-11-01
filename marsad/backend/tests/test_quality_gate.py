"""The enrollment photo quality gate, end to end without a model (docs/ML_PIPELINE.md, R-QUALITY).

ENROLL_QUALITY_GATE is off by default. With it on, the inference worker measures the one face in
each enrollment photo and judges it by mrsad_ml's calibrated thresholds, and enrollment refuses a
poor photo the way it refuses a photo with no face: by index, with what to do about it.
"""

import io

import pytest
import torch
from mrsad_ml import QUALITY_ADVICE, DetectedFace, EmbedderInfo, RecognitionPipeline
from PIL import Image

from app.core.inference import FaceVector, ModelInfo, PhotoFaces, WorkerConfig
from app.core.inference import pool as inference
from app.features.enrollment.services.enrollment_service import PhotoProblem, _check_photos
from app.main import create_app
from tests.conftest import make_settings

LANDMARKS = ((40.0, 60.0), (80.0, 60.0), (60.0, 80.0), (45.0, 100.0), (75.0, 100.0))


class OneFaceDetector:
    """Always finds one frontal face whose crop is `crop`."""

    def __init__(self, crop: torch.Tensor) -> None:
        self.crop = crop

    def detect(self, image: Image.Image) -> list[DetectedFace]:
        return [DetectedFace((0.0, 0.0, 120.0, 140.0), 0.999, self.crop, LANDMARKS)]


class UnitEmbedder:
    info = EmbedderInfo(source="vggface2", model_version="a" * 64, dimensions=4)

    def embed(self, crops: torch.Tensor) -> torch.Tensor:
        return torch.nn.functional.normalize(torch.ones((crops.shape[0], 4)), dim=1)


class OneModelLoader:
    def __init__(self, pipeline: RecognitionPipeline) -> None:
        self.pipeline = pipeline

    def recognition(self) -> RecognitionPipeline:
        return self.pipeline


def textured(level: float) -> torch.Tensor:
    """A sharp, contrasty crop scaled to a mean grey `level` (0-255)."""
    generator = torch.Generator().manual_seed(7)
    noise = torch.rand((1, 160, 160), generator=generator).repeat(3, 1, 1)
    return noise * (2 * level)


def jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (200, 200), (120, 120, 120)).save(buffer, format="JPEG")
    return buffer.getvalue()


def worker(monkeypatch: pytest.MonkeyPatch, crop: torch.Tensor, *, gate: bool) -> None:
    config = WorkerConfig(
        checkpoint_path=None,
        source="vggface2",
        margin=20,
        min_face_size=40,
        min_probability=0.95,
        torch_threads=1,
        quality_gate=gate,
    )
    state = inference._WorkerState(
        models=OneModelLoader(RecognitionPipeline(OneFaceDetector(crop), UnitEmbedder())),  # type: ignore[arg-type]
        info=ModelInfo("vggface2", "a" * 64, 4),
        config=config,
    )
    monkeypatch.setattr(inference, "_STATE", state)


def test_the_pipeline_measures_quality_only_when_asked() -> None:
    pipeline = RecognitionPipeline(OneFaceDetector(textured(120)), UnitEmbedder())
    image = Image.new("RGB", (200, 200))
    (plain,) = pipeline.faces(image)
    assert plain.quality is None
    (measured,) = pipeline.faces(image, quality=True)
    assert measured.quality is not None
    assert measured.quality.brightness == pytest.approx(120, abs=2)
    assert measured.embedding == plain.embedding  # measuring changes nothing else


def test_with_the_gate_off_the_worker_never_judges(monkeypatch: pytest.MonkeyPatch) -> None:
    worker(monkeypatch, textured(10), gate=False)  # a very dark face
    (photo,) = inference._embed_photos([jpeg()])
    assert len(photo.faces) == 1
    assert photo.quality_reasons == ()


def test_with_the_gate_on_a_dark_photo_comes_back_with_its_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker(monkeypatch, textured(10), gate=True)
    (photo,) = inference._embed_photos([jpeg()])
    assert "too_dark" in photo.quality_reasons


def test_with_the_gate_on_a_good_photo_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    worker(monkeypatch, textured(120), gate=True)
    (photo,) = inference._embed_photos([jpeg()])
    assert len(photo.faces) == 1
    assert photo.quality_reasons == ()


def test_enrollment_refuses_a_poor_photo_by_index_with_what_to_do() -> None:
    face = FaceVector((0.0, 0.0, 100.0, 100.0), 0.99, (1.0, 0.0))
    photos = [
        PhotoFaces(faces=(face,)),
        PhotoFaces(faces=(face,), quality_reasons=("too_blurry", "too_dark")),
    ]
    assert _check_photos(photos) == [
        PhotoProblem(
            1,
            "poor_quality",
            f"{QUALITY_ADVICE['too_blurry']} {QUALITY_ADVICE['too_dark']}",
        )
    ]


async def test_the_worker_gets_the_gate_and_the_yolo_settings() -> None:
    """main.py hands the environment's settings to the inference worker, YOLO_* included."""
    settings = make_settings(
        enroll_quality_gate=True, yolo_person_confidence=0.5, yolo_image_size=960
    )
    app = create_app(settings, run_background_tasks=False)
    try:
        config = app.state.inference_pool._config
        assert config.quality_gate is True
        assert (config.yolo_person_confidence, config.yolo_image_size) == (0.5, 960)
        assert (config.yolo_weights, config.yolo_phone_confidence) == (
            settings.yolo_weights,
            settings.yolo_phone_confidence,
        )
    finally:
        await app.state.sis_client.aclose()
        await app.state.db.dispose()


def test_the_gate_is_off_unless_the_environment_turns_it_on() -> None:
    assert make_settings().enroll_quality_gate is False
