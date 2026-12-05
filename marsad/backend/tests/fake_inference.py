from __future__ import annotations

import hashlib
import io

import numpy as np
from PIL import Image, ImageDraw

from app.features.enrollment.models import EMBEDDING_DIMENSIONS
from app.features.inference import (
    FaceVector,
    InferencePool,
    InferenceUnavailableError,
    ModelInfo,
    ObjectBox,
    PhotoFaces,
    SceneResult,
    WorkerConfig,
)

STUB_MODEL_VERSION = "a" * 64
OTHER_MODEL_VERSION = "b" * 64


def vector_for(identity: str, *, variant: int = 0, spread: float = 0.05) -> list[float]:
    """A unit vector for `identity`; `variant` nudges it the way a second photo would."""
    seed = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:8], "big")
    base = np.random.default_rng(seed).normal(size=EMBEDDING_DIMENSIONS)
    if variant:
        noise = np.random.default_rng(seed + variant).normal(size=EMBEDDING_DIMENSIONS)
        base = base / np.linalg.norm(base) + spread * noise / np.linalg.norm(noise)
    return list(base / np.linalg.norm(base))


def photo(identity: str, variant: int = 0) -> bytes:
    return f"face:{identity}#{variant}".encode() if variant else f"face:{identity}".encode()


def _faces_for(payload: bytes) -> PhotoFaces:
    text = payload.decode("utf-8", errors="replace")
    if text == "broken":
        return PhotoFaces(faces=(), error="unreadable image: UnidentifiedImageError")
    if text == "noface":
        return PhotoFaces(faces=())
    if text == "twofaces":
        return PhotoFaces(
            faces=(
                _face(vector_for("alice"), 0.99),
                _face(vector_for("bob"), 0.97),
            )
        )
    identity, _, variant = text.removeprefix("face:").partition("#")
    return PhotoFaces(faces=(_face(vector_for(identity, variant=int(variant or 0)), 0.99),))


SEAT_BODY = (400.0, 200.0, 560.0, 560.0)
SEAT_FACE = (440.0, 220.0, 520.0, 320.0)
NEXT_TO_SEAT = (480.0, 210.0, 620.0, 550.0)
ON_THE_DESK = (470.0, 400.0, 486.0, 440.0)


def room(identity: str, *, phone: bool = False, extra_person: bool = False, face: bool = True):
    """A room-camera frame: `identity` at their desk, plus whatever else is in shot."""
    return (
        f"room:{identity}"
        + ("" if face else "-face")
        + ("+phone" if phone else "")
        + ("+person" if extra_person else "")
    ).encode()


ROOM_FRAME = (960, 640)
SOI_MARKER = bytes([0xFF, 0xD8])
COM_MARKER = bytes([0xFF, 0xFE])


def room_jpeg(
    identity: str,
    *,
    phone: bool = False,
    extra_person: bool = False,
    face: bool = True,
    shade: int = 0,
) -> bytes:
    """A real JPEG room frame that carries `room(...)`'s instruction in a comment segment."""
    image = Image.new("RGB", ROOM_FRAME, (40 + shade % 50, 42, 48))
    draw = ImageDraw.Draw(image)
    draw.rectangle(SEAT_BODY, outline=(200, 200, 200), width=3)
    if phone:
        draw.rectangle(ON_THE_DESK, fill=(20, 20, 20))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    jpeg = buffer.getvalue()
    instruction = room(identity, phone=phone, extra_person=extra_person, face=face)
    comment = COM_MARKER + (len(instruction) + 2).to_bytes(2, "big") + instruction
    return jpeg[:2] + comment + jpeg[2:]


def _instruction_in(payload: bytes) -> bytes:
    if payload[:4] == SOI_MARKER + COM_MARKER:
        length = int.from_bytes(payload[4:6], "big")
        return payload[6 : 4 + length]
    return payload


def _scene_for(payload: bytes, *, embed_faces: bool) -> SceneResult:
    text = _instruction_in(payload).decode("utf-8", errors="replace")
    if text == "broken":
        return SceneResult(faces=(), people=(), phones=(), error="unreadable image")
    body = text.removeprefix("room:")
    identity = body.split("+")[0].removesuffix("-face")

    faces: tuple[FaceVector, ...] = ()
    if not body.split("+")[0].endswith("-face"):
        vector = vector_for(identity) if embed_faces else None
        faces = (
            FaceVector(
                box=SEAT_FACE,
                probability=0.99,
                embedding=tuple(vector) if vector is not None else (),
            ),
        )

    people = [ObjectBox(box=SEAT_BODY, confidence=0.93)]
    if "+person" in body:
        people.append(ObjectBox(box=NEXT_TO_SEAT, confidence=0.9))
    phones = (ObjectBox(box=ON_THE_DESK, confidence=0.85),) if "+phone" in body else ()
    return SceneResult(faces=faces, people=tuple(people), phones=phones)


def _face(embedding: list[float], probability: float) -> FaceVector:
    return FaceVector(
        box=(10.0, 10.0, 110.0, 110.0), probability=probability, embedding=tuple(embedding)
    )


class StubInferencePool(InferencePool):
    """Answers like the real pool, without loading a model or starting a process."""

    def __init__(
        self, *, model_version: str = STUB_MODEL_VERSION, unavailable: str | None = None
    ) -> None:
        super().__init__(
            WorkerConfig(
                checkpoint_path="stub",
                source="finetuned",
                margin=20,
                min_face_size=40,
                min_probability=0.95,
                torch_threads=1,
            )
        )
        self._unavailable = unavailable
        self.calls: list[list[bytes]] = []
        self.scenes: list[tuple[bytes, bool]] = []
        if unavailable is None:
            self._info = ModelInfo("finetuned", model_version, EMBEDDING_DIMENSIONS)

    async def start(self) -> ModelInfo:
        if self._unavailable is not None:
            raise InferenceUnavailableError(self._unavailable)
        assert self._info is not None
        return self._info

    async def embed_photos(self, images: list[bytes]) -> list[PhotoFaces]:
        await self.start()
        self.calls.append(list(images))
        return [_faces_for(payload) for payload in images]

    async def detect_scene(self, payload: bytes, *, embed_faces: bool = True) -> SceneResult:
        await self.start()
        self.scenes.append((payload, embed_faces))
        return _scene_for(payload, embed_faces=embed_faces)

    @property
    def status(self) -> str:  # type: ignore[override]
        return "unavailable" if self._unavailable else "ready"

    def shutdown(self) -> None:
        return None
