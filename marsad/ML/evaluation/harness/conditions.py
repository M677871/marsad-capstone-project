"""Query conditions: how recognition holds up when the live face is worse than the enrollment photo.

Enrollment photos stay clean (the director retakes a bad one); only the QUERY photo, the face the
camera sees, is changed. Two kinds:

* **natural**: pose, from MTCNN's own landmarks on the unchanged photo (`pose_bucket`): frontal,
  half turned, turned. Real variation, nothing synthetic.
* **synthetic** (`CONDITIONS`): a fixed, seeded transform of the whole query photograph, then the
  platform's own detection and embedding. They say how the pipeline degrades and what a change is
  worth under that condition; they do not say how often a classroom looks like that.

LFW carries no glasses or mask labels, so there is no natural glasses or mask breakdown; `masked`
is a synthetic stand-in (a flat, mask-coloured polygon over the lower face, placed from the clean
photo's landmarks).

Each condition's detections, vectors and quality measurements are cached in the harness cache
(never the repo); no image is written anywhere.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from harness.faces import ImageDetections
from harness.lfw import EvalSet

#: Bumped whenever a transform or the cached fields change.
CONDITION_FORMAT = 1

#: Quality fields stored per face, in this order (mrsad_ml FaceQuality).
QUALITY_FIELDS = ("sharpness", "brightness", "contrast", "face_size", "yaw", "roll", "probability")

Transform = Callable[[Image.Image, ImageDetections, np.random.Generator], Image.Image]


def _noise(image: Image.Image, sigma: float, rng: np.random.Generator) -> Image.Image:
    pixels = np.asarray(image, dtype=np.float32)
    noisy = pixels + rng.normal(0.0, sigma, pixels.shape).astype(np.float32)
    return Image.fromarray(np.clip(np.rint(noisy), 0, 255).astype(np.uint8))


def _dim(image: Image.Image, _: ImageDetections, rng: np.random.Generator) -> Image.Image:
    return _noise(ImageEnhance.Brightness(image).enhance(0.4), 3.0, rng)


def _dark(image: Image.Image, _: ImageDetections, rng: np.random.Generator) -> Image.Image:
    return _noise(ImageEnhance.Brightness(image).enhance(0.2), 5.0, rng)


def _blur(image: Image.Image, _: ImageDetections, __: np.random.Generator) -> Image.Image:
    return image.filter(ImageFilter.GaussianBlur(radius=2))


def _motion(image: Image.Image, _: ImageDetections, __: np.random.Generator) -> Image.Image:
    return Image.fromarray(cv2.blur(np.asarray(image), (9, 1)))


def _small(image: Image.Image, _: ImageDetections, __: np.random.Generator) -> Image.Image:
    return image.resize((round(image.width * 0.4), round(image.height * 0.4)), Image.Resampling.BILINEAR)


def _masked(image: Image.Image, clean: ImageDetections, _: np.random.Generator) -> Image.Image:
    """A surgical-mask-like polygon from just below the eyes' line to the bottom of the face."""
    if clean.subject is None:
        return image
    face = clean.faces[clean.subject]
    if len(face.landmarks) < 5:
        return image
    (lx, ly), (rx, ry), (nx, ny), _, _ = face.landmarks
    x1, _, x2, y2 = face.box
    eye_y = (ly + ry) / 2
    top = eye_y + 0.55 * (ny - eye_y)
    width = x2 - x1
    covered = image.copy()
    ImageDraw.Draw(covered).polygon(
        [
            (x1 + 0.04 * width, top + 0.15 * (y2 - top)),
            (nx - 0.25 * width, top),
            (nx + 0.25 * width, top),
            (x2 - 0.04 * width, top + 0.15 * (y2 - top)),
            (x2 - 0.12 * width, y2),
            (x1 + 0.12 * width, y2),
        ],
        fill=(176, 196, 214),
    )
    return covered


#: name -> (what is done, transform). Each is applied to the whole query photograph.
CONDITIONS: dict[str, tuple[str, Transform]] = {
    "dim": ("brightness x0.4 and sensor noise (sigma 3)", _dim),
    "dark": ("brightness x0.2 and sensor noise (sigma 5)", _dark),
    "blur": ("out of focus: Gaussian blur, radius 2", _blur),
    "motion": ("movement: horizontal motion blur, 9 px", _motion),
    "small": ("far from the camera: photo scaled to 0.4 (face about 45 px)", _small),
    "masked": ("synthetic mask over the lower face", _masked),
}

#: Natural pose buckets by yaw (nose offset from the eyes' midpoint / eye distance).
POSE_BUCKETS = (("frontal", 0.0, 0.15), ("half_turned", 0.15, 0.30), ("turned", 0.30, math.inf))


def yaw(landmarks: Sequence[tuple[float, float]]) -> float | None:
    """The quality gate's yaw (preprocessing/quality_measurements.py), from the landmarks alone."""
    if len(landmarks) < 3:
        return None
    (lx, ly), (rx, ry), (nx, _) = landmarks[0], landmarks[1], landmarks[2]
    eye_distance = math.hypot(rx - lx, ry - ly) or 1.0
    return abs(nx - (lx + rx) / 2) / eye_distance


def pose_bucket(detections: ImageDetections) -> str | None:
    if detections.subject is None:
        return None
    value = yaw(detections.faces[detections.subject].landmarks)
    if value is None:
        return None
    return next(name for name, low, high in POSE_BUCKETS if low <= value < high)


@dataclass(frozen=True)
class ConditionFaces:
    """What the platform found in each transformed query photo, in `indices` order."""

    name: str
    indices: np.ndarray
    #: (n, 512) unit vectors of the subject face; zero where none was found.
    vectors: np.ndarray
    #: True when a face was kept and the subject (nearest the centre) was embedded.
    found: np.ndarray
    #: How many faces the detector kept.
    faces: np.ndarray
    #: (n, 7) the subject's quality measurements (QUALITY_FIELDS); NaN where none was found.
    quality: np.ndarray

    def row_of(self) -> dict[int, int]:
        return {int(index): row for row, index in enumerate(self.indices)}


def _subject(found: Sequence[object], width: int, height: int) -> int | None:
    if not found:
        return None
    cx, cy = width / 2, height / 2

    def distance(face: object) -> float:
        box = face.box  # type: ignore[attr-defined]
        return ((box[0] + box[2]) / 2 - cx) ** 2 + ((box[1] + box[3]) / 2 - cy) ** 2

    return min(range(len(found)), key=lambda i: distance(found[i]))


def condition_faces(
    name: str,
    evalset: EvalSet,
    indices: Sequence[int],
    clean: Sequence[ImageDetections],
    detector: object,
    embedder: object,
    cache_dir: Path,
    *,
    prepare: Callable[[Image.Image], Image.Image] | None = None,
    prepare_tag: str = "",
) -> ConditionFaces:
    """Transform each query photo (`name`, or "clean"), then detect, measure and embed it the way
    the platform does. `prepare` is an optional query-side step applied after the transform and
    before detection (an experiment such as low-light correction); `prepare_tag` names it in the
    cache key."""
    from mrsad_ml import measure_quality
    from mrsad_ml import stack_faces as stack

    selection = hashlib.sha256(",".join(map(str, indices)).encode()).hexdigest()[:10]
    variant = f"{name}+{prepare_tag}" if prepare_tag else name
    key = f"cond-v{CONDITION_FORMAT}-{variant}-{evalset.fingerprint}-{selection}"
    path = cache_dir / f"{key}.npz"
    if path.is_file():
        data = np.load(path)
        return ConditionFaces(
            name, data["indices"], data["vectors"], data["found"], data["faces"], data["quality"]
        )
    # A cached run over a larger selection holds these photos too: take its rows.
    for other in sorted(cache_dir.glob(f"cond-v{CONDITION_FORMAT}-{variant}-{evalset.fingerprint}-*.npz")):
        data = np.load(other)
        row = {int(index): position for position, index in enumerate(data["indices"])}
        if all(int(index) in row for index in indices):
            take = [row[int(index)] for index in indices]
            return ConditionFaces(
                name,
                np.asarray(indices),
                data["vectors"][take],
                data["found"][take],
                data["faces"][take],
                data["quality"][take],
            )

    transform = CONDITIONS[name][1] if name != "clean" else None
    count = len(indices)
    vectors = np.zeros((count, 512), dtype=np.float32)
    found_mask = np.zeros(count, dtype=bool)
    faces_kept = np.zeros(count, dtype=np.int16)
    quality = np.full((count, len(QUALITY_FIELDS)), np.nan, dtype=np.float64)
    started = time.monotonic()
    for row, index in enumerate(indices):
        rng = np.random.default_rng([CONDITION_FORMAT, int(index), sum(map(ord, name))])
        with Image.open(evalset.paths[index]) as handle:
            image = handle.convert("RGB")
        if transform is not None:
            image = transform(image, clean[index], rng)
        if prepare is not None:
            image = prepare(image)
        found = detector.detect(image)  # type: ignore[attr-defined]
        faces_kept[row] = len(found)
        subject = _subject(found, image.width, image.height)
        if subject is not None:
            face = found[subject]
            measured = measure_quality(face.crop, face.box, face.landmarks, face.probability)
            quality[row] = [getattr(measured, field) for field in QUALITY_FIELDS]
            vectors[row] = embedder.embed(stack([face])).numpy()[0]  # type: ignore[attr-defined]
            found_mask[row] = True
        if row % 250 == 0:
            rate = (row + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  {key}: {row + 1}/{count} ({rate:.1f}/s)", file=sys.stderr, flush=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez(
        path,
        indices=np.asarray(indices),
        vectors=vectors,
        found=found_mask,
        faces=faces_kept,
        quality=quality,
    )
    (cache_dir / f"{key}.json").write_text(
        json.dumps(
            {"condition": name, "prepare": prepare_tag, "images": count, "found": int(found_mask.sum())}
        ),
        encoding="utf-8",
    )
    return ConditionFaces(name, np.asarray(indices), vectors, found_mask, faces_kept, quality)
