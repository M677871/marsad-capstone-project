from __future__ import annotations

import asyncio
import functools
import io
import logging
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from multiprocessing import get_context
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol

from mrsad_ml import ObjectDetectorConfig

if TYPE_CHECKING:
    from mrsad_ml import EmbeddedFace, ModelLoader

logger = logging.getLogger("app.inference")

PoolStatus = Literal["ready", "not_started", "not_configured", "unavailable"]

MAX_IMAGE_PIXELS = 50_000_000


@dataclass(frozen=True)
class WorkerConfig:
    """Everything a worker process needs."""

    checkpoint_path: str | None
    source: Literal["finetuned", "vggface2"]
    margin: int
    min_face_size: int
    min_probability: float
    torch_threads: int
    yolo_weights: str = ObjectDetectorConfig.weights
    yolo_image_size: int = ObjectDetectorConfig.image_size
    yolo_person_confidence: float = ObjectDetectorConfig.person_confidence
    yolo_phone_confidence: float = ObjectDetectorConfig.phone_confidence
    quality_gate: bool = False
    multi_face_channels_last: bool = True


@dataclass(frozen=True)
class FaceVector:
    box: tuple[float, float, float, float]
    probability: float
    embedding: tuple[float, ...]


@dataclass(frozen=True)
class PhotoFaces:
    """What one submitted photo contained."""

    faces: tuple[FaceVector, ...]
    error: str | None = None
    quality_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class ObjectBox:
    box: tuple[float, float, float, float]
    confidence: float


@dataclass(frozen=True)
class SceneResult:
    """One exam frame: who is in it, and what they are holding."""

    faces: tuple[FaceVector, ...]
    people: tuple[ObjectBox, ...]
    phones: tuple[ObjectBox, ...]
    error: str | None = None


@dataclass(frozen=True)
class ModelInfo:
    source: str
    model_version: str
    dimensions: int


@dataclass
class _WorkerState:
    models: ModelLoader
    info: ModelInfo
    config: WorkerConfig


_STATE: _WorkerState | None = None


def _initialise(config: WorkerConfig) -> None:
    global _STATE
    from mrsad_ml import (
        BatchLayoutConfig,
        EmbedderConfig,
        FaceDetectorConfig,
        ModelLoader,
        ObjectDetectorConfig,
    )
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

    models = ModelLoader(
        face_detector=FaceDetectorConfig(
            margin=config.margin,
            min_face_size=config.min_face_size,
            min_probability=config.min_probability,
        ),
        embedder=EmbedderConfig(
            source=config.source,
            checkpoint_path=config.checkpoint_path,
            torch_threads=config.torch_threads or None,
        ),
        object_detector=ObjectDetectorConfig(
            weights=config.yolo_weights,
            image_size=config.yolo_image_size,
            person_confidence=config.yolo_person_confidence,
            phone_confidence=config.yolo_phone_confidence,
        ),
        batch_layout=BatchLayoutConfig(multi_face_channels_last=config.multi_face_channels_last),
    )
    info = models.recognition().info
    _STATE = _WorkerState(
        models=models,
        info=ModelInfo(
            source=info.source, model_version=info.model_version, dimensions=info.dimensions
        ),
        config=config,
    )


def _require_state() -> _WorkerState:
    if _STATE is None:  # pragma: no cover - the initialiser always runs first
        raise RuntimeError("inference worker was not initialised")
    return _STATE


def _model_info() -> ModelInfo:
    return _require_state().info


def _vectors(found: Sequence[EmbeddedFace]) -> tuple[FaceVector, ...]:
    return tuple(
        FaceVector(box=face.box, probability=face.probability, embedding=face.embedding)
        for face in found
    )


def _detect_scene(payload: bytes, *, embed_faces: bool) -> SceneResult:
    from PIL import Image, UnidentifiedImageError

    state = _require_state()
    try:
        with Image.open(io.BytesIO(payload)) as handle:
            image = handle.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        return SceneResult((), (), (), error=f"unreadable image: {type(exc).__name__}")

    scene = state.models.proctoring().scene(image, embed_faces=embed_faces)
    return SceneResult(
        faces=_vectors(scene.faces),
        people=tuple(ObjectBox(d.box, d.confidence) for d in scene.people),
        phones=tuple(ObjectBox(d.box, d.confidence) for d in scene.phones),
    )


def _detect_scene_positional(payload: bytes, embed_faces: bool) -> SceneResult:
    return _detect_scene(payload, embed_faces=embed_faces)


def _quality_reasons(found: Sequence[EmbeddedFace]) -> tuple[str, ...]:
    from mrsad_ml import QualityConfig, judge_quality

    if len(found) != 1 or found[0].quality is None:
        return ()
    return judge_quality(found[0].quality, QualityConfig(enabled=True)).reasons


def _embed_photos(images: list[bytes]) -> list[PhotoFaces]:
    from PIL import Image, UnidentifiedImageError

    state = _require_state()
    gate = state.config.quality_gate
    results: list[PhotoFaces] = []
    for payload in images:
        try:
            with Image.open(io.BytesIO(payload)) as handle:
                image = handle.convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            results.append(PhotoFaces(faces=(), error=f"unreadable image: {type(exc).__name__}"))
            continue
        found = state.models.recognition().faces(image, quality=gate)
        results.append(
            PhotoFaces(
                faces=_vectors(found), quality_reasons=_quality_reasons(found) if gate else ()
            )
        )
    return results


class InferenceUnavailableError(RuntimeError):
    """The models could not be loaded."""


class FaceInference(Protocol):
    """What features need from face inference (docs/backend.md)."""

    @property
    def status(self) -> PoolStatus: ...

    @property
    def model_info(self) -> ModelInfo | None: ...

    async def start(self) -> ModelInfo: ...

    async def embed_photos(self, images: list[bytes]) -> list[PhotoFaces]: ...

    async def detect_scene(self, payload: bytes, *, embed_faces: bool = True) -> SceneResult: ...


class InferencePool:
    """Owns the process pool."""

    def __init__(self, config: WorkerConfig, *, workers: int = 1, timeout_seconds: float = 120.0):
        self._config = config
        self._workers = max(1, workers)
        self._timeout = timeout_seconds
        self._executor: ProcessPoolExecutor | None = None
        self._info: ModelInfo | None = None
        self._failure: str | None = None
        self._lock = asyncio.Lock()

    @property
    def status(self) -> PoolStatus:
        if self._info is not None:
            return "ready"
        if self._failure is not None:
            return "unavailable"
        if self._config.source == "finetuned" and not self._config.checkpoint_path:
            return "not_configured"
        return "not_started"

    @property
    def failure_reason(self) -> str | None:
        return self._failure

    @property
    def model_info(self) -> ModelInfo | None:
        return self._info

    async def start(self) -> ModelInfo:
        """Build the pool and confirm the models actually load."""
        async with self._lock:
            if self._info is not None:
                return self._info
            if self._failure is not None:
                raise InferenceUnavailableError(self._failure)

            if self._config.source == "finetuned":
                path = self._config.checkpoint_path
                if not path:
                    self._failure = (
                        "FACE_CHECKPOINT_PATH is not set, so face recognition is disabled"
                    )
                    raise InferenceUnavailableError(self._failure)
                if not await asyncio.to_thread(Path(path).is_file):
                    self._failure = f"face recognition checkpoint not found at {path}"
                    raise InferenceUnavailableError(self._failure)

            executor = ProcessPoolExecutor(
                max_workers=self._workers,
                mp_context=get_context("spawn"),
                initializer=_initialise,
                initargs=(self._config,),
            )
            try:
                info = await self._run(executor, _model_info)
            except Exception as exc:
                executor.shutdown(wait=False, cancel_futures=True)
                self._failure = f"{type(exc).__name__}: {exc}"
                logger.error("inference pool failed to start: %s", self._failure)
                raise InferenceUnavailableError(self._failure) from exc

            self._executor, self._info = executor, info
            logger.info(
                "inference ready: %s model, version %s, %d worker(s)",
                info.source,
                info.model_version[:16],
                self._workers,
            )
            return info

    async def embed_photos(self, images: list[bytes]) -> list[PhotoFaces]:
        await self.start()
        assert self._executor is not None  # noqa: S101 - start() sets it or raises
        return await self._run(self._executor, _embed_photos, images)

    async def detect_scene(self, payload: bytes, *, embed_faces: bool = True) -> SceneResult:
        """One exam frame: faces, people and phones."""
        await self.start()
        assert self._executor is not None  # noqa: S101 - start() sets it or raises
        return await self._run(self._executor, _detect_scene_positional, payload, embed_faces)

    async def _run[T](
        self, executor: ProcessPoolExecutor, fn: Callable[..., T], *args: object
    ) -> T:
        loop = asyncio.get_running_loop()
        call = loop.run_in_executor(executor, functools.partial(fn, *args))
        return await asyncio.wait_for(call, self._timeout)

    def shutdown(self) -> None:
        """Called from the lifespan."""
        if self._executor is not None:
            self._executor.shutdown(wait=True, cancel_futures=True)
            self._executor = None
            self._info = None
