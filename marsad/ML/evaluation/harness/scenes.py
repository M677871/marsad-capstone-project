"""Classroom-camera scenes with no enrolled person in them, composed in memory.

The failure being diagnosed (2026-11-05): a live attendance camera pointed at a wall with a painting
marked a student present. No recorded classroom footage exists (docs/ML_DATA_COLLECTION.md), so
these fixtures rebuild that class of scene from what is on this machine: LFW one-photo strangers
(public, never enrolled anywhere) placed into a 1280x720 frame, the size the live page captures.

* ``wall``: an empty painted wall (no face at all);
* ``painting``: a stranger's photo turned painting-like (smoothed, colour-quantised, warm, framed);
* ``poster``: a stranger's photo printed and pinned up (washed out, white border);
* ``screen``: a stranger on a monitor (blue cast, scanlines, glare, a dark bezel);
* ``partial``: a stranger cut by the edge of the frame;
* ``small``: a stranger far from the camera (face about 45 px);
* ``blurry``: a stranger out of focus.

These say whether, and how often, such a scene can get a student marked; they are synthetic and
do not say how often a real room looks like that. Each scene is seen in several jittered frames
(`harness/jitter.py`), detected with every face kept (`keep_all`, as the platform does), and every
kept face embedded. Vectors, boxes and probabilities are cached; no image is written anywhere.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from harness.jitter import jitter_frame
from harness.lfw import EvalSet

#: Bumped whenever a scene or the cached fields change.
SCENE_FORMAT = 1
WIDTH, HEIGHT = 1280, 720


def wall(rng: np.random.Generator) -> Image.Image:
    """A painted wall: smooth shading, fine texture, a darker skirting board."""
    coarse = rng.normal(0.0, 1.0, (9, 16)).astype(np.float32)
    shade = np.asarray(
        Image.fromarray(((coarse - coarse.min()) / (np.ptp(coarse) + 1e-6) * 255).astype(np.uint8)).resize(
            (WIDTH, HEIGHT), Image.Resampling.BICUBIC
        ),
        dtype=np.float32,
    )
    base = np.empty((HEIGHT, WIDTH, 3), dtype=np.float32)
    for channel, value in enumerate((214.0, 205.0, 188.0)):
        base[:, :, channel] = value - 10.0 + shade / 255.0 * 20.0
    base += rng.normal(0.0, 2.0, base.shape).astype(np.float32)
    base[HEIGHT - 60 :, :, :] *= 0.62
    return Image.fromarray(np.clip(np.rint(base), 0, 255).astype(np.uint8))


def _painting(face: Image.Image) -> Image.Image:
    art = face.resize((260, 260), Image.Resampling.LANCZOS).filter(ImageFilter.ModeFilter(5))
    art = ImageOps.posterize(art, 3)
    art = ImageEnhance.Color(art).enhance(0.75)
    warm = np.asarray(art, dtype=np.float32) * np.asarray([1.05, 0.98, 0.86], dtype=np.float32)
    art = Image.fromarray(np.clip(warm, 0, 255).astype(np.uint8))
    framed = Image.new("RGB", (art.width + 36, art.height + 36), (92, 60, 35))
    framed.paste(art, (18, 18))
    return framed


def _poster(face: Image.Image) -> Image.Image:
    printed = face.resize((230, 230), Image.Resampling.LANCZOS)
    printed = ImageEnhance.Brightness(ImageEnhance.Contrast(printed).enhance(0.8)).enhance(1.1)
    bordered = Image.new("RGB", (printed.width + 28, printed.height + 28), (246, 246, 242))
    bordered.paste(printed, (14, 14))
    return bordered


def _screen(face: Image.Image) -> Image.Image:
    shown = np.asarray(face.resize((240, 240), Image.Resampling.LANCZOS), dtype=np.float32)
    shown *= np.asarray([0.85, 0.95, 1.12], dtype=np.float32)
    shown[::3, :, :] *= 0.8
    glare = np.linspace(0.0, 22.0, shown.shape[1], dtype=np.float32)[None, :, None]
    shown = np.clip(shown + glare, 0, 255).astype(np.uint8)
    monitor = Image.new("RGB", (300, 300), (24, 24, 26))
    monitor.paste(Image.fromarray(shown), (30, 30))
    return monitor


def _place(scene: Image.Image, item: Image.Image, x: int, y: int) -> Image.Image:
    out = scene.copy()
    out.paste(item, (x, y))
    return out


#: name -> (what it is, builder(stranger photo or None, rng) -> 1280x720 frame)
SCENES: dict[str, tuple[str, Callable[[Image.Image | None, np.random.Generator], Image.Image]]] = {
    "wall": ("an empty painted wall", lambda _f, rng: wall(rng)),
    "painting": (
        "a framed, painting-like portrait (smoothed, 3-bit colour, warm cast), face ~115 px",
        lambda f, rng: _place(wall(rng), _painting(f), 820, 140),  # type: ignore[arg-type]
    ),
    "poster": (
        "a printed photo pinned to the wall (washed out, white border), face ~100 px",
        lambda f, rng: _place(wall(rng), _poster(f), 300, 170),  # type: ignore[arg-type]
    ),
    "screen": (
        "a face on a monitor (blue cast, scanlines, glare, bezel), face ~105 px",
        lambda f, rng: _place(wall(rng), _screen(f), 700, 200),  # type: ignore[arg-type]
    ),
    "partial": (
        "a stranger cut by the left edge of the frame (40% outside), face ~140 px",
        lambda f, rng: _place(wall(rng), f.resize((320, 320), Image.Resampling.LANCZOS), -130, 200),  # type: ignore[union-attr]
    ),
    "small": (
        "a stranger far from the camera, face ~45-50 px",
        lambda f, rng: _place(wall(rng), f.resize((110, 110), Image.Resampling.LANCZOS), 600, 300),  # type: ignore[union-attr]
    ),
    "blurry": (
        "a stranger out of focus (Gaussian blur, radius 3), face ~115 px",
        lambda f, rng: _place(
            wall(rng), f.resize((260, 260), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(3)), 500, 200  # type: ignore[union-attr]
        ),
    ),
}


@dataclass(frozen=True)
class SceneFaces:
    """Every face the platform kept in every frame of every scene of one kind."""

    name: str
    #: per scene (stranger), per frame: rows into the face arrays
    frames: list[list[list[int]]]
    vectors: np.ndarray  # (faces, 512)
    probability: np.ndarray  # (faces,)
    boxes: np.ndarray  # (faces, 4)
    sources: np.ndarray  # the stranger image index of each scene

    @property
    def faces_per_frame(self) -> list[int]:
        return [len(frame) for scene in self.frames for frame in scene]


def scene_faces(
    name: str,
    evalset: EvalSet,
    strangers: Sequence[int],
    detector: object,
    embedder: object,
    cache_dir: Path,
    *,
    frames: int = 3,
) -> SceneFaces:
    """Build each scene around each stranger (`wall` ignores the stranger), show it `frames`
    times with webcam jitter, detect every face as the platform does and embed every one."""
    from mrsad_ml import stack_faces as stack

    selection = hashlib.sha256(",".join(map(str, strangers)).encode()).hexdigest()[:10]
    key = f"scene-v{SCENE_FORMAT}-{name}-f{frames}-{evalset.fingerprint}-{selection}"
    path = cache_dir / f"{key}.npz"
    if path.is_file():
        data = np.load(path)
        counts = data["counts"]
        layout: list[list[list[int]]] = []
        cursor = 0
        for scene_counts in counts:
            scene: list[list[int]] = []
            for count in scene_counts:
                scene.append(list(range(cursor, cursor + int(count))))
                cursor += int(count)
            layout.append(scene)
        return SceneFaces(name, layout, data["vectors"], data["probability"], data["boxes"], data["sources"])

    build = SCENES[name][1]
    vectors: list[np.ndarray] = []
    probability: list[float] = []
    boxes: list[tuple[float, float, float, float]] = []
    counts = np.zeros((len(strangers), frames), dtype=np.int16)
    layout = []
    started = time.monotonic()
    for row, index in enumerate(strangers):
        rng = np.random.default_rng([SCENE_FORMAT, int(index), sum(map(ord, name))])
        with Image.open(evalset.paths[index]) as handle:
            face = handle.convert("RGB")
        composed = build(face, rng)
        scene_rows: list[list[int]] = []
        for frame in range(frames):
            seen = jitter_frame(composed, rng)
            found = detector.detect(seen)  # type: ignore[attr-defined]
            rows: list[int] = []
            if found:
                embedded = embedder.embed(stack(found)).numpy()  # type: ignore[attr-defined]
                for face_found, vector in zip(found, embedded, strict=True):
                    rows.append(len(vectors))
                    vectors.append(vector)
                    probability.append(float(face_found.probability))
                    boxes.append(face_found.box)
            counts[row, frame] = len(rows)
            scene_rows.append(rows)
        layout.append(scene_rows)
        if row % 50 == 0:
            rate = (row + 1) / max(time.monotonic() - started, 1e-6)
            print(f"  {key}: {row + 1}/{len(strangers)} ({rate:.2f} scenes/s)", file=sys.stderr, flush=True)
    stacked = np.stack(vectors) if vectors else np.zeros((0, 512), dtype=np.float32)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez(
        path,
        counts=counts,
        vectors=stacked,
        probability=np.asarray(probability, dtype=np.float64),
        boxes=np.asarray(boxes, dtype=np.float64).reshape(-1, 4),
        sources=np.asarray(strangers),
    )
    (cache_dir / f"{key}.json").write_text(
        json.dumps({"scene": name, "scenes": len(strangers), "frames": frames, "faces": len(vectors)}),
        encoding="utf-8",
    )
    return SceneFaces(
        name,
        layout,
        stacked,
        np.asarray(probability, dtype=np.float64),
        np.asarray(boxes, dtype=np.float64).reshape(-1, 4),
        np.asarray(strangers),
    )


def preview(name: str, face: Image.Image, seed: int = 0) -> Image.Image:
    """The composed scene, for a person to look at (never saved by the harness)."""
    return SCENES[name][1](face, np.random.default_rng(seed))


__all__ = ["SCENES", "SceneFaces", "preview", "scene_faces", "wall"]
