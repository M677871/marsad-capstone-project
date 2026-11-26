from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from harness.lfw import EvalSet

DETECTION_FORMAT = 1


@dataclass(frozen=True)
class FaceRecord:
    box: tuple[float, float, float, float]
    probability: float
    landmarks: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class ImageDetections:
    width: int
    height: int
    faces: tuple[FaceRecord, ...]
    subject: int | None

    @property
    def single(self) -> bool:
        """What enrollment requires: exactly one face (spec §4.3)."""
        return len(self.faces) == 1


def default_cache_dir() -> Path:
    return Path.home() / ".cache" / "mrsad_eval"


def _subject_index(faces: Sequence[FaceRecord], width: int, height: int) -> int | None:
    if not faces:
        return None
    cx, cy = width / 2, height / 2

    def distance(face: FaceRecord) -> float:
        fx = (face.box[0] + face.box[2]) / 2
        fy = (face.box[1] + face.box[3]) / 2
        return (fx - cx) ** 2 + (fy - cy) ** 2

    return min(range(len(faces)), key=lambda index: distance(faces[index]))


def detect_image(detector: object, image: Image.Image) -> ImageDetections:
    """The platform's own `detect`: kept faces, most confident first, with their landmarks."""
    rgb = image.convert("RGB")
    faces = [
        FaceRecord(box=face.box, probability=face.probability, landmarks=face.landmarks or ())
        for face in detector.detect(rgb)  # type: ignore[attr-defined]
    ]
    return ImageDetections(rgb.width, rgb.height, tuple(faces), _subject_index(faces, rgb.width, rgb.height))


def detections(
    evalset: EvalSet, detector: object, cache_dir: Path, *, label: str
) -> list[ImageDetections]:
    """Stage 1 for every image, from the cache when it is there."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = (
        f"detections-v{DETECTION_FORMAT}-{evalset.fingerprint}-m{detector._mtcnn.margin}"  # type: ignore[attr-defined]
        f"-s{detector.min_face_size}-p{detector.min_probability}.json"  # type: ignore[attr-defined]
    )
    path = cache_dir / key
    if path.is_file():
        rows = json.loads(path.read_text(encoding="utf-8"))
        return [
            ImageDetections(
                row["width"],
                row["height"],
                tuple(
                    FaceRecord(tuple(f["box"]), f["probability"], tuple(map(tuple, f["landmarks"])))
                    for f in row["faces"]
                ),
                row["subject"],
            )
            for row in rows
        ]

    found: list[ImageDetections] = []
    started = time.monotonic()
    for index, image_path in enumerate(evalset.paths):
        with Image.open(image_path) as handle:
            found.append(detect_image(detector, handle))
        if index % 250 == 0:
            rate = (index + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  {label}: detected {index + 1}/{len(evalset)} ({rate:.1f}/s)", file=sys.stderr, flush=True)
    path.write_text(json.dumps([asdict(row) for row in found]), encoding="utf-8")
    return found


CropFn = Callable[[Image.Image, FaceRecord], torch.Tensor]
EmbedFn = Callable[[torch.Tensor], torch.Tensor]


def platform_crop(detector: object) -> CropFn:
    """Exactly the crop the platform's detector returns for a box (MtcnnFaceDetector.crop)."""

    def crop(image: Image.Image, face: FaceRecord) -> torch.Tensor:
        return detector.crop(image, face.box)  # type: ignore[attr-defined, no-any-return]

    return crop


def embeddings(
    evalset: EvalSet,
    found: Sequence[ImageDetections],
    crop: CropFn,
    embed: EmbedFn,
    cache_dir: Path,
    *,
    variant: str,
    model_version: str,
    label: str,
    batch: int = 64,
) -> tuple[np.ndarray, np.ndarray]:
    """Stage 2: one unit vector per image (its subject face), and a mask of images with a face."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"emb-{variant}-{evalset.fingerprint}-{model_version[:12]}.npz"
    if path.is_file():
        data = np.load(path)
        return data["vectors"], data["mask"]

    vectors = np.zeros((len(evalset), 512), dtype=np.float32)
    mask = np.zeros(len(evalset), dtype=bool)
    pending: list[tuple[int, torch.Tensor]] = []
    started = time.monotonic()

    def flush() -> None:
        if not pending:
            return
        stacked = torch.stack([tensor for _, tensor in pending])
        out = embed(stacked).numpy()
        for (index, _), row in zip(pending, out, strict=True):
            vectors[index] = row
            mask[index] = True
        pending.clear()

    for index, (image_path, row) in enumerate(zip(evalset.paths, found, strict=True)):
        if row.subject is None:
            continue
        with Image.open(image_path) as handle:
            pending.append((index, crop(handle.convert("RGB"), row.faces[row.subject])))
        if len(pending) >= batch:
            flush()
        if index % 500 == 0:
            rate = (index + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  {label}: embedded {index + 1}/{len(evalset)} ({rate:.1f}/s)", file=sys.stderr, flush=True)
    flush()
    np.savez(path, vectors=vectors, mask=mask)
    return vectors, mask


def check_against_platform(
    evalset: EvalSet,
    found: Sequence[ImageDetections],
    detector: object,
    embedder: object,
    vectors: np.ndarray,
    *,
    sample: int = 40,
) -> dict[str, object]:
    """Run the platform's own FaceDetector.detect + FaceEmbedder.embed on a sample and compare."""
    from mrsad_ml import stack_faces as stack

    indices = [i for i, row in enumerate(found) if row.subject is not None]
    step = max(1, len(indices) // sample)
    chosen = indices[::step][:sample]
    box_mismatch = vector_mismatch = 0
    worst = 0.0
    for index in chosen:
        with Image.open(evalset.paths[index]) as handle:
            faces = detector.detect(handle.convert("RGB"))  # type: ignore[attr-defined]
        row = found[index]
        if len(faces) != len(row.faces) or any(
            not np.allclose(face.box, record.box, atol=1e-4)
            for face, record in zip(faces, row.faces, strict=True)
        ):
            box_mismatch += 1
            continue
        platform = embedder.embed(stack([faces[row.subject]])).numpy()[0]  # type: ignore[attr-defined]
        difference = float(np.abs(platform - vectors[index]).max())
        worst = max(worst, difference)
        if difference > 1e-5:
            vector_mismatch += 1
    return {
        "images_checked": len(chosen),
        "detections_differ": box_mismatch,
        "vectors_differ": vector_mismatch,
        "largest_vector_difference": worst,
    }
