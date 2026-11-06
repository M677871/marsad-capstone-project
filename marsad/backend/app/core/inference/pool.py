"""Model serving: a process pool that owns the ML models (plan §10, D-ML-3).

Inference is CPU-bound and holds the GIL for long stretches, so it runs in separate processes
rather than on the event loop. The pool is created with the **spawn** start method (the only one
Windows has, and the only safe one for torch), and its initialiser loads the detector and the
embedder **once per worker process** — loading a 112 MB checkpoint per request would dominate
every call.

The workers are **stateless**: they take image bytes and return vectors. Every decision — who a
face belongs to, whether a batch is consistent, what gets written — stays in the API process
where the database and the audit trail are.

Nothing here writes an image anywhere. Bytes arrive, vectors leave, and the bytes are dropped
when the call returns (spec §4.3).
"""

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

#: What `/api/health` reports. "not_configured" means a fine-tuned checkpoint was asked for but
#: no path was given (a fresh clone); "not_started" means the models simply are not loaded yet.
PoolStatus = Literal["ready", "not_started", "not_configured", "unavailable"]

#: Refuse absurd images before decoding them: a 100 MP "photo" is a resource attack, not a face.
MAX_IMAGE_PIXELS = 50_000_000


@dataclass(frozen=True)
class WorkerConfig:
    """Everything a worker process needs. Must be picklable — plain values only."""

    checkpoint_path: str | None
    source: Literal["finetuned", "vggface2"]
    margin: int
    min_face_size: int
    min_probability: float
    torch_threads: int
    # Object detection is loaded lazily: a lecture never needs YOLO, and loading it into every
    # worker would cost memory and startup time for nothing. The defaults are the package's own.
    yolo_weights: str = ObjectDetectorConfig.weights
    yolo_image_size: int = ObjectDetectorConfig.image_size
    yolo_person_confidence: float = ObjectDetectorConfig.person_confidence
    yolo_phone_confidence: float = ObjectDetectorConfig.phone_confidence
    #: ENROLL_QUALITY_GATE: measure and judge each enrollment photo's face (mrsad_ml quality).
    quality_gate: bool = False
    #: INFERENCE_MULTI_FACE_CHANNELS_LAST: several faces reach the embedder channels-last.
    multi_face_channels_last: bool = True


@dataclass(frozen=True)
class FaceVector:
    box: tuple[float, float, float, float]
    probability: float
    embedding: tuple[float, ...]


@dataclass(frozen=True)
class PhotoFaces:
    """What one submitted photo contained. `error` is set only for an undecodable image."""

    faces: tuple[FaceVector, ...]
    error: str | None = None
    #: With the quality gate on: why the photo's one face is too poor to enroll (mrsad_ml reason
    #: codes, in check order). Empty when it passes, when the gate is off, or when the photo does
    #: not hold exactly one face (refused for that instead).
    quality_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class ObjectBox:
    box: tuple[float, float, float, float]
    confidence: float


@dataclass(frozen=True)
class SceneResult:
    """One exam frame: who is in it, and what they are holding.

    Faces and objects come back together because they are found in the same decoded image —
    splitting them would decode the JPEG twice for no reason.
    """

    faces: tuple[FaceVector, ...]
    people: tuple[ObjectBox, ...]
    phones: tuple[ObjectBox, ...]
    error: str | None = None


@dataclass(frozen=True)
class ModelInfo:
    source: str
    model_version: str
    dimensions: int


# --------------------------------------------------------------------------------------------
# Worker-process side. `_STATE` is per-process and built once by the initialiser.
# --------------------------------------------------------------------------------------------
@dataclass
class _WorkerState:
    #: Builds each model once: the face models at start-up, YOLO on the first exam frame.
    models: ModelLoader
    info: ModelInfo
    config: WorkerConfig


_STATE: _WorkerState | None = None


def _initialise(config: WorkerConfig) -> None:
    """Runs once in each worker process. Import torch here, never in the API process."""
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
    # The face models load now, so a missing or mismatched checkpoint fails the start-up rather
    # than somebody's first enrollment.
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
    """The pipeline's typed faces as the plain, picklable values the API process receives."""
    return tuple(
        FaceVector(box=face.box, probability=face.probability, embedding=face.embedding)
        for face in found
    )


def _detect_scene(payload: bytes, *, embed_faces: bool) -> SceneResult:
    """Faces plus people and phones, from one decode of one exam frame.

    `embed_faces` is False once pre-attendance has closed: the monitoring checks only need to
    know *whether* a face is visible in a seat, not whose it is, and embedding every face in a
    full room is the most expensive thing in the pipeline.
    """
    from PIL import Image, UnidentifiedImageError

    state = _require_state()
    try:
        with Image.open(io.BytesIO(payload)) as handle:
            image = handle.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        return SceneResult((), (), (), error=f"unreadable image: {type(exc).__name__}")

    # YOLO is built on the first exam frame, then kept: loading it costs a second and a few
    # hundred MB, and a lecture never needs it.
    scene = state.models.proctoring().scene(image, embed_faces=embed_faces)
    return SceneResult(
        faces=_vectors(scene.faces),
        people=tuple(ObjectBox(d.box, d.confidence) for d in scene.people),
        phones=tuple(ObjectBox(d.box, d.confidence) for d in scene.phones),
    )


def _detect_scene_positional(payload: bytes, embed_faces: bool) -> SceneResult:
    """Positional wrapper: the pool dispatches through `functools.partial`."""
    return _detect_scene(payload, embed_faces=embed_faces)


def _quality_reasons(found: Sequence[EmbeddedFace]) -> tuple[str, ...]:
    """Why a photo's one face is too poor to enroll, by mrsad_ml's calibrated thresholds."""
    from mrsad_ml import QualityConfig, judge_quality

    if len(found) != 1 or found[0].quality is None:
        return ()
    return judge_quality(found[0].quality, QualityConfig(enabled=True)).reasons


def _embed_photos(images: list[bytes]) -> list[PhotoFaces]:
    """Detect and embed every face in each image. The bytes are never written to disk."""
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


# --------------------------------------------------------------------------------------------
# API-process side
# --------------------------------------------------------------------------------------------
class InferenceUnavailableError(RuntimeError):
    """The models could not be loaded. Surfaced to callers as 503 with the reason."""


class FaceInference(Protocol):
    """What features need from face inference (docs/ARCHITECTURE_REFACTOR.md D2, L1).

    `InferencePool` below is the implementation. Depending on this instead means a caller can be
    exercised without a process pool, and a test double can satisfy it without inheriting one.
    """

    @property
    def status(self) -> PoolStatus: ...

    @property
    def model_info(self) -> ModelInfo | None: ...

    async def start(self) -> ModelInfo: ...

    async def embed_photos(self, images: list[bytes]) -> list[PhotoFaces]: ...

    async def detect_scene(self, payload: bytes, *, embed_faces: bool = True) -> SceneResult: ...


class InferencePool:
    """Owns the process pool. One instance per application, held on `app.state`."""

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
        # Stock VGGFace2 needs no configured file, so "not configured" would be a false
        # statement: the pool simply has not been started yet (warmup off, or nothing has
        # asked for inference).
        return "not_started"

    @property
    def failure_reason(self) -> str | None:
        return self._failure

    @property
    def model_info(self) -> ModelInfo | None:
        return self._info

    async def start(self) -> ModelInfo:
        """Build the pool and confirm the models actually load. Safe to call repeatedly."""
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
                # The first call proves the initialiser ran, which proves the strict load worked.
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
        """Called from the lifespan. Leaving worker processes behind is not acceptable."""
        if self._executor is not None:
            self._executor.shutdown(wait=True, cancel_futures=True)
            self._executor = None
            self._info = None
