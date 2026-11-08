"""One low-grade camera for everything: enrollment photos and live frames from the same webcam.

LFW photographs come from many good cameras. A classroom deployment enrolls and recognises through
the same webcam, in the same light. Faces seen through a low-grade camera lose detail in the same
way, and two different people's degraded faces look more alike to the network than their clean
photographs do. `webcam` is a fixed, seeded proxy for that (downscale, sensor noise, JPEG at a
webcam's quality, upscale), applied to BOTH sides, enrollment and query: it shows whether the
false-accept thresholds measured on LFW hold when every face comes from one poor camera. It is a
proxy, not a measurement of any real camera.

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
from PIL import Image

from harness.lfw import EvalSet

DOMAIN_FORMAT = 1
DESCRIPTION = "downscale to 45%, sensor noise (sigma 3), JPEG quality 70, upscale back (both sides)"


def webcam(image: Image.Image, rng: np.random.Generator) -> Image.Image:
    small = image.resize((round(image.width * 0.45), round(image.height * 0.45)), Image.Resampling.BILINEAR)
    pixels = np.asarray(small, dtype=np.float32)
    noisy = np.clip(np.rint(pixels + rng.normal(0.0, 3.0, pixels.shape)), 0, 255).astype(np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(noisy).save(buffer, format="JPEG", quality=70)
    buffer.seek(0)
    with Image.open(buffer) as decoded:
        return decoded.convert("RGB").resize(image.size, Image.Resampling.BILINEAR)


def _subject(found: Sequence[object], width: int, height: int) -> int | None:
    if not found:
        return None
    cx, cy = width / 2, height / 2

    def distance(face: object) -> float:
        box = face.box  # type: ignore[attr-defined]
        return ((box[0] + box[2]) / 2 - cx) ** 2 + ((box[1] + box[3]) / 2 - cy) ** 2

    return min(range(len(found)), key=lambda i: distance(found[i]))


def webcam_vectors(
    evalset: EvalSet, indices: Sequence[int], detector: object, embedder: object, cache_dir: Path
) -> tuple[np.ndarray, np.ndarray]:
    """(n images of the whole set, 512) vectors of each listed photo's subject seen through
    `webcam`, and the found mask; rows not listed stay zero / False."""
    from mrsad_ml import stack_faces as stack

    selection = hashlib.sha256(",".join(map(str, indices)).encode()).hexdigest()[:10]
    key = f"domain-v{DOMAIN_FORMAT}-webcam-{evalset.fingerprint}-{selection}"
    path = cache_dir / f"{key}.npz"
    if path.is_file():
        data = np.load(path)
        return data["vectors"], data["found"]
    vectors = np.zeros((len(evalset), 512), dtype=np.float32)
    found_mask = np.zeros(len(evalset), dtype=bool)
    started = time.monotonic()
    for row, index in enumerate(indices):
        rng = np.random.default_rng([DOMAIN_FORMAT, int(index)])
        with Image.open(evalset.paths[index]) as handle:
            seen = webcam(handle.convert("RGB"), rng)
        found = detector.detect(seen)  # type: ignore[attr-defined]
        subject = _subject(found, seen.width, seen.height)
        if subject is not None:
            vectors[index] = embedder.embed(stack([found[subject]])).numpy()[0]  # type: ignore[attr-defined]
            found_mask[index] = True
        if row % 500 == 0:
            rate = (row + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  {key}: {row + 1}/{len(indices)} ({rate:.1f}/s)", file=sys.stderr, flush=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez(path, vectors=vectors, found=found_mask)
    (cache_dir / f"{key}.json").write_text(
        json.dumps({"images": len(indices), "found": int(found_mask.sum())}), encoding="utf-8"
    )
    return vectors, found_mask
