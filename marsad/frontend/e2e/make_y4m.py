"""Build a Y4M video from real LFW photographs, for Chromium's fake camera.

    python e2e/make_y4m.py Abdullah_Gul out.y4m [--seconds 12]

Chromium can be pointed at a Y4M file instead of a webcam
(`--use-file-for-fake-video-capture`), which is how the Phase 6 end-to-end test drives the real
camera path: real photographs, the real MTCNN detector and the real embedder, with only the
*sensor* replaced.

The output is deliberately **not committed** — it is a few hundred MB of derived data, and it is
rebuilt from the LFW download in seconds.

Each photo is centred on a 640x480 frame at a size a classroom camera would produce, and held
for a fraction of a second, so the detector sees the same person from several real angles rather
than one still repeated.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

LFW = Path.home() / "scikit_learn_data" / "lfw_home" / "lfw_funneled"
WIDTH, HEIGHT, FPS = 640, 480, 10


def frame_from(path: Path) -> np.ndarray:
    """One 640x480 RGB frame with the photograph centred and enlarged."""
    with Image.open(path) as handle:
        photo = handle.convert("RGB")
    # LFW faces sit in the middle ~50% of a 250x250 image; scaling to 400px tall puts the face
    # at roughly the size a face occupies in a classroom camera's view of a front row.
    scale = 400 / photo.height
    photo = photo.resize((int(photo.width * scale), 400), Image.LANCZOS)

    canvas = Image.new("RGB", (WIDTH, HEIGHT), (32, 32, 32))
    canvas.paste(photo, ((WIDTH - photo.width) // 2, (HEIGHT - photo.height) // 2))
    return np.asarray(canvas, dtype=np.uint8)


def to_i420(rgb: np.ndarray) -> bytes:
    """RGB -> planar YUV 4:2:0, which is the only format the fake capture device accepts."""
    r, g, b = (rgb[:, :, channel].astype(np.float32) for channel in range(3))
    y = 0.299 * r + 0.587 * g + 0.114 * b
    u = -0.168736 * r - 0.331264 * g + 0.5 * b + 128
    v = 0.5 * r - 0.418688 * g - 0.081312 * b + 128
    # Chroma is subsampled by averaging each 2x2 block, not by dropping samples: dropping would
    # add colour fringing that the detector would have to see through.
    u_small = u.reshape(HEIGHT // 2, 2, WIDTH // 2, 2).mean(axis=(1, 3))
    v_small = v.reshape(HEIGHT // 2, 2, WIDTH // 2, 2).mean(axis=(1, 3))
    return (
        np.clip(y, 0, 255).astype(np.uint8).tobytes()
        + np.clip(u_small, 0, 255).astype(np.uint8).tobytes()
        + np.clip(v_small, 0, 255).astype(np.uint8).tobytes()
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identity", help="an LFW folder name, e.g. Abdullah_Gul")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=float, default=12.0)
    parser.add_argument("--skip", type=int, default=0, help="skip the first N photos")
    parser.add_argument("--limit", type=int, default=0, help="use at most N photos")
    args = parser.parse_args()

    folder = LFW / args.identity
    if not folder.is_dir():
        print(f"no such LFW identity: {folder}", file=sys.stderr)
        return 2
    photos = sorted(folder.glob("*.jpg"))[args.skip :]
    if args.limit:
        photos = photos[: args.limit]
    if not photos:
        print("no photos left after --skip/--limit", file=sys.stderr)
        return 2

    frames = [frame_from(path) for path in photos]
    total = int(args.seconds * FPS)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("wb") as out:
        out.write(f"YUV4MPEG2 W{WIDTH} H{HEIGHT} F{FPS}:1 Ip A1:1 C420\n".encode("ascii"))
        for index in range(total):
            out.write(b"FRAME\n")
            out.write(to_i420(frames[index % len(frames)]))

    size_mb = args.output.stat().st_size / 1024 / 1024
    print(
        f"{args.output}: {total} frames ({args.seconds:.0f}s at {FPS}fps) "
        f"from {len(photos)} photographs of {args.identity}, {size_mb:.0f} MB"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
