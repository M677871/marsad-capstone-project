from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
from PIL import Image

TARGET = 110.0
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
