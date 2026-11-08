"""Query-side preparations of a live frame, before detection (exploration, R-LOWLIGHT).

Each takes the whole frame and returns it changed or untouched. They only ever touch frames that
are dark overall (mean luma below `trigger`), so an ordinary frame is passed through as is and its
vectors cannot change. Enrollment photos are never prepared: a prepared live face is compared
against vectors made exactly as before, so the stored embeddings and `model_version` stand.

* `gain:<trigger>`  a linear brightness gain that brings the frame's mean luma to TARGET, the way
  a camera's auto-exposure would have (noise scales with the picture, so its ratio is unchanged);
* `gamma:<trigger>` an adaptive gamma curve that maps the frame's mean luma to TARGET.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
from PIL import Image

#: Where a corrected frame's mean luma lands (the clean benchmark photos' median is near it).
TARGET = 110.0
#: BT.601 luma weights, as the quality measurements use them.
LUMA = np.asarray([0.299, 0.587, 0.114], dtype=np.float32)

Prep = Callable[[Image.Image], Image.Image]


def _mean_luma(pixels: np.ndarray) -> float:
    return float((pixels.astype(np.float32) @ LUMA).mean())


def gain(trigger: float) -> Prep:
    def prep(image: Image.Image) -> Image.Image:
        pixels = np.asarray(image)
        mean = _mean_luma(pixels)
        if mean >= trigger or mean <= 0.5:
            return image
        scaled = np.clip(np.rint(pixels.astype(np.float32) * (TARGET / mean)), 0, 255)
        return Image.fromarray(scaled.astype(np.uint8))

    return prep


def gamma(trigger: float) -> Prep:
    def prep(image: Image.Image) -> Image.Image:
        pixels = np.asarray(image)
        mean = _mean_luma(pixels)
        if mean >= trigger or mean <= 0.5:
            return image
        exponent = math.log(TARGET / 255.0) / math.log(mean / 255.0)
        table = np.clip(np.rint(255.0 * (np.arange(256) / 255.0) ** exponent), 0, 255).astype(np.uint8)
        return Image.fromarray(table[pixels])

    return prep


def get(name: str) -> Prep:
    kind, _, value = name.partition(":")
    if kind == "gain":
        return gain(float(value))
    if kind == "gamma":
        return gamma(float(value))
    raise SystemExit(f"unknown query preparation {name!r} (gain:<trigger> or gamma:<trigger>)")
