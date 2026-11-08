"""Consecutive frames of a still scene: the same picture, seen again and again by a webcam.

A face that does not move (a painting, a poster, a photo on a screen, or a person sitting very
still) reaches the matcher as almost the same vector on every frame: K-of-T then confirms whatever
the first frame said, because its errors are fully correlated. LFW has no video, so each "frame"
here is the photograph with what changes between two webcam frames of a still scene: sensor noise,
a pixel or two of shift, a small change of exposure, and the live page's JPEG encoding (quality
0.92, `frontend/src/shared/hooks/useCamera.js`). Each frame is then detected and embedded by the
platform's own detector and embedder.

This is an assumption, stated as one: real consecutive frames of a living person differ by more
(breathing, blinking, small head movements). The jittered frames are the still extreme.

Vectors are cached in the harness cache (never the repo); no image is written anywhere.
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

from harness.lfw import EvalSet

#: Bumped whenever the jitter or the cached fields change.
JITTER_FORMAT = 1
#: The live page's JPEG quality.
JPEG_QUALITY = 92


def jitter_frame(image: Image.Image, rng: np.random.Generator) -> Image.Image:
    """One webcam frame of a still scene: shift, exposure flicker, sensor noise, JPEG."""
    dx, dy = (int(v) for v in rng.integers(-2, 3, size=2))
    shifted = image.transform(
        image.size, Image.Transform.AFFINE, (1, 0, -dx, 0, 1, -dy), resample=Image.Resampling.BILINEAR
    )
    lit = ImageEnhance.Brightness(shifted).enhance(float(rng.uniform(0.97, 1.03)))
    pixels = np.asarray(lit, dtype=np.float32)
    noisy = np.clip(np.rint(pixels + rng.normal(0.0, 2.5, pixels.shape)), 0, 255).astype(np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(noisy).save(buffer, format="JPEG", quality=JPEG_QUALITY)
    buffer.seek(0)
    with Image.open(buffer) as decoded:
        return decoded.convert("RGB")


def _subject(found: Sequence[object], width: int, height: int) -> int | None:
    if not found:
        return None
    cx, cy = width / 2, height / 2

    def distance(face: object) -> float:
        box = face.box  # type: ignore[attr-defined]
        return ((box[0] + box[2]) / 2 - cx) ** 2 + ((box[1] + box[3]) / 2 - cy) ** 2

    return min(range(len(found)), key=lambda i: distance(found[i]))


def jittered_vectors(
    evalset: EvalSet,
    indices: Sequence[int],
    detector: object,
    embedder: object,
    cache_dir: Path,
    *,
    frames: int = 4,
) -> tuple[np.ndarray, np.ndarray]:
    """(n, frames, 512) vectors of each photo's subject face in `frames` jittered frames, and
    (n, frames) found masks. Seeded per image, so every run sees the same frames."""
    from mrsad_ml import stack_faces as stack

    selection = hashlib.sha256(",".join(map(str, indices)).encode()).hexdigest()[:10]
    key = f"jitter-v{JITTER_FORMAT}-f{frames}-{evalset.fingerprint}-{selection}"
    path = cache_dir / f"{key}.npz"
    if path.is_file():
        data = np.load(path)
        return data["vectors"], data["found"]
    vectors = np.zeros((len(indices), frames, 512), dtype=np.float32)
    found_mask = np.zeros((len(indices), frames), dtype=bool)
    started = time.monotonic()
    for row, index in enumerate(indices):
        rng = np.random.default_rng([JITTER_FORMAT, int(index)])
        with Image.open(evalset.paths[index]) as handle:
            image = handle.convert("RGB")
        for frame in range(frames):
            seen = jitter_frame(image, rng)
            found = detector.detect(seen)  # type: ignore[attr-defined]
            subject = _subject(found, seen.width, seen.height)
            if subject is not None:
                vectors[row, frame] = embedder.embed(stack([found[subject]])).numpy()[0]  # type: ignore[attr-defined]
                found_mask[row, frame] = True
        if row % 200 == 0:
            rate = (row + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  {key}: {row + 1}/{len(indices)} ({rate:.1f} photos/s)", file=sys.stderr, flush=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez(path, indices=np.asarray(indices), vectors=vectors, found=found_mask)
    (cache_dir / f"{key}.json").write_text(
        json.dumps({"photos": len(indices), "frames": frames, "found": int(found_mask.sum())}), encoding="utf-8"
    )
    return vectors, found_mask
