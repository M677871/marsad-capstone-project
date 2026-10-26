"""Detection and embedding through `mrsad_ml`, with a cache outside the repository.

Two stages, cached separately, because they cost very different amounts:

1. **Detection** (MTCNN, ~0.1-0.2 s per image on CPU) runs once per image set and detector
   setting. It records every kept face's box, probability and five landmarks, and which face is
   the photograph's subject: LFW centres its subject, so it is the face nearest the centre.
2. **Embedding** (the 512-d model) runs per pipeline variant. A variant that only changes what
   happens after detection (the crop, test-time augmentation) reuses stage 1.

The baseline variant reproduces the platform's request path exactly: `FaceDetector`'s MTCNN with
the platform's margin, minimum size and probability; the crop that `FaceDetector.detect` returns
(`MTCNN.extract` of the box); and `FaceEmbedder.embed`. `check_against_platform` proves that on a
sample, by running the platform's own `FaceDetector.detect` and comparing crops and vectors.

The cache lives in `~/.cache/mrsad_eval` (or `--cache-dir`), never in the repo. Nothing in it is
an image: boxes, landmarks and vectors only.
"""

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

#: Bumped whenever the cached data's meaning changes, so an old cache is never misread.
DETECTION_FORMAT = 1


@dataclass(frozen=True)
class FaceRecord:
    box: tuple[float, float, float, float]
    probability: float
    #: Five (x, y) landmarks from MTCNN: eyes, nose, mouth corners.
    landmarks: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class ImageDetections:
    width: int
    height: int
    #: Kept faces (platform thresholds), most confident first, exactly as FaceDetector orders them.
    faces: tuple[FaceRecord, ...]
    #: Index into `faces` of the photograph's subject, or None when no face was kept.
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


#: A crop function: (rgb image, subject face) -> (3, 160, 160) float tensor, values 0-255.
CropFn = Callable[[Image.Image, FaceRecord], torch.Tensor]
#: An embedding function: (N, 3, 160, 160) crops -> (N, 512) unit vectors.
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
    """Stage 2: one unit vector per image (its subject face), and a mask of images with a face.

    Images with no kept face get a zero row and False in the mask: the platform would not have
    produced a vector for them either.
    """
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
    """Run the platform's own FaceDetector.detect + FaceEmbedder.embed on a sample and compare.

    Proves the harness's cached stage-1 selection and crop are the platform's, so the baseline
    numbers describe what the API computes.
    """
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
