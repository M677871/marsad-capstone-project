from __future__ import annotations

import statistics
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import psutil
import torch
from PIL import Image

from harness.latency import hall_frame, lecture_frame
from harness.lfw import lfw_dir

CLIENT_PAUSE_SECONDS = 0.4


def lecture_frame_720(photo: Path) -> Image.Image:
    """One face on 1280x720, the face as large as on the 640x480 lecture frame."""
    with Image.open(photo) as handle:
        image = handle.convert("RGB")
    image = image.resize((int(image.width * 400 / image.height), 400), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (1280, 720), (32, 32, 32))
    canvas.paste(image, ((1280 - image.width) // 2, (720 - image.height) // 2))
    return canvas


def frames(seats: tuple[int, ...] = (4, 9, 16)) -> dict[str, Image.Image]:
    root = lfw_dir()
    photos = sorted(
        path
        for person in sorted(root.iterdir())[:40]
        if person.is_dir()
        for path in sorted(person.glob("*.jpg"))[:1]
    )
    out = {"lecture-480": lecture_frame(photos[0]), "lecture-720": lecture_frame_720(photos[0])}
    out.update({f"hall-{n}": hall_frame(photos, n) for n in seats})
    return out


def _timed(fn: Callable[[], object], *, warmup: int, runs: int) -> dict[str, float]:
    for _ in range(warmup):
        fn()
    samples = []
    for _ in range(runs):
        started = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - started) * 1000)
    samples.sort()
    return {
        "p50_ms": round(statistics.median(samples), 1),
        "p95_ms": round(samples[min(len(samples) - 1, int(0.95 * len(samples)))], 1),
    }


def resident_mib() -> float:
    return psutil.Process().memory_info().rss / 2**20


def peak_mib() -> float | None:
    info = psutil.Process().memory_info()
    peak = getattr(info, "peak_wset", None)
    return peak / 2**20 if peak is not None else None


def measure(
    *,
    detect: Callable[[Image.Image], list[object]],
    embed: Callable[[Image.Image, list[object]], object],
    objects: Callable[[Image.Image], object] | None,
    threads: int,
    warmup: int = 3,
    runs: int = 15,
) -> dict[str, object]:
    torch.set_num_threads(threads)
    out: dict[str, object] = {"torch_threads": threads, "runs": runs, "warmup": warmup, "frames": {}}
    for name, frame in frames().items():
        found = detect(frame)
        row: dict[str, object] = {"size": f"{frame.width}x{frame.height}", "faces_found": len(found)}
        row["detect"] = _timed(lambda f=frame: detect(f), warmup=warmup, runs=runs)
        row["embed"] = (
            _timed(lambda fr=frame, fa=found: embed(fr, fa), warmup=warmup, runs=runs)
            if found
            else {"p50_ms": 0.0, "p95_ms": 0.0}
        )
        detect_ms, embed_ms = row["detect"]["p50_ms"], row["embed"]["p50_ms"]  # type: ignore[index]
        attendance = detect_ms + embed_ms
        row["attendance_frame_ms"] = round(attendance, 1)
        row["live_page_fps"] = round(1.0 / (CLIENT_PAUSE_SECONDS + attendance / 1000), 2)
        if objects is not None:
            row["yolo"] = _timed(lambda f=frame: objects(f), warmup=warmup, runs=runs)
            yolo_ms = row["yolo"]["p50_ms"]  # type: ignore[index]
            row["exam_monitoring_ms"] = round(detect_ms + yolo_ms, 1)
            row["exam_monitoring_fps"] = round(1000 / (detect_ms + yolo_ms), 2)
        out["frames"][name] = row  # type: ignore[index]
    out["resident_mib"] = round(resident_mib(), 1)
    peak = peak_mib()
    out["peak_mib"] = round(peak, 1) if peak is not None else None
    out["numpy"] = np.__version__
    out["torch"] = torch.__version__
    return out
