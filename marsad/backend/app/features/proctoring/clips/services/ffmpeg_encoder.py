"""Frames to an H.264 MP4 that plays in any browser, through ffmpeg.

**Which ffmpeg.** The pinned `imageio-ffmpeg` package ships a static ffmpeg binary in every
platform wheel; on this project's Windows machine that is ffmpeg 7.1 (gyan.dev, GPL build)
with libx264, checked by running it. `CLIP_FFMPEG_PATH` points at another binary instead. If
neither is usable, `find_ffmpeg` raises `EncoderUnavailableError` naming the fix, the API logs
it loudly at startup, and every clip fails with that reason — nothing pretends to have
recorded.

**What it writes.** H.264 (libx264), yuv420p, `+faststart` (the index first, so a browser can
start playing and seek before the whole file has arrived), no audio, at a constant frame rate.

**Constant frame rate from real timestamps.** Frames arrive whenever the camera page sends
them — every 0.2 to 1 s depending on the room. `window.plan_frames` decides which received frame
each output frame shows (sample and hold), and those JPEGs are piped to ffmpeg in that order at
the target rate. Nothing is ever written to disk except the finished clip.

**Off the frame path, and gentle with the CPU.** `encode` blocks, so the worker runs it in a
thread; ffmpeg itself is a separate process with one decoding and one encoding thread, at
below-normal priority, so the inference pool keeps the processor when both want it.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from app.features.proctoring.clips.services.clip_window import jpeg_dimensions, plan_frames
from app.features.proctoring.clips.services.ports import (
    ClipEncodingError,
    Crop,
    EncodedClip,
    EncoderUnavailableError,
    Frame,
)

logger = logging.getLogger("app.proctoring.clips")

#: ffmpeg's own error text is kept on the clip row, trimmed to what fits.
MAX_REASON = 300


def find_ffmpeg(configured: Path | None = None) -> Path:
    """The ffmpeg binary to use, or `EncoderUnavailableError` saying exactly what to do."""
    if configured is not None:
        if not configured.is_file():
            raise EncoderUnavailableError(
                f"CLIP_FFMPEG_PATH is set to {configured}, but there is no file there."
            )
        return configured
    try:
        import imageio_ffmpeg  # pinned in requirements.txt; ships the binary in its wheel

        path = Path(imageio_ffmpeg.get_ffmpeg_exe())
    except (ImportError, RuntimeError, OSError) as exc:
        raise EncoderUnavailableError(
            "ffmpeg is not available, so evidence clips cannot be made. Install the pinned "
            "imageio-ffmpeg package (pip install -r requirements.txt) or set CLIP_FFMPEG_PATH "
            f"to an ffmpeg binary with libx264. ({type(exc).__name__})"
        ) from exc
    if not path.is_file():
        raise EncoderUnavailableError(f"imageio-ffmpeg reports ffmpeg at {path}, which is missing.")
    return path


def check_ffmpeg(binary: Path) -> str:
    """Prove the binary runs and can encode H.264; return its version line."""
    try:
        result = subprocess.run(  # noqa: S603 - a fixed argument list, no shell
            [str(binary), "-hide_banner", "-encoders"],
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EncoderUnavailableError(f"ffmpeg at {binary} could not be run: {exc}") from exc
    if result.returncode != 0 or b"libx264" not in result.stdout:
        raise EncoderUnavailableError(
            f"ffmpeg at {binary} has no libx264 encoder, so it cannot write browser-playable H.264."
        )
    version = subprocess.run(  # noqa: S603
        [str(binary), "-hide_banner", "-version"], capture_output=True, timeout=20, check=False
    )
    return version.stdout.decode(errors="replace").splitlines()[0] if version.stdout else "ffmpeg"


def _low_priority() -> dict[str, object]:
    """Let the inference pool win when both want the processor."""
    if sys.platform == "win32":
        flags = subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW
        return {"creationflags": flags}
    return {}


def _nice_prefix() -> list[str]:
    if sys.platform != "win32" and (nice := shutil.which("nice")) is not None:
        return [nice, "-n", "10"]
    return []


class FfmpegClipEncoder:
    """`ClipEncoder` backed by the ffmpeg binary. Stateless; safe to share between threads."""

    def __init__(
        self,
        ffmpeg: Path,
        *,
        preset: str = "veryfast",
        crf: int = 28,
        timeout_seconds: float = 120.0,
    ) -> None:
        self.ffmpeg = ffmpeg
        self.preset = preset
        self.crf = crf
        self.timeout_seconds = timeout_seconds

    def command(
        self, *, fps: int, crop: Crop | None, size: tuple[int, int] | None, out: Path
    ) -> list[str]:
        filters: list[str] = []
        if size is not None:
            # Every frame to the first frame's size, so one odd frame cannot break the encode.
            filters.append(f"scale={size[0]}:{size[1]}")
        if crop is not None:
            filters.append(f"crop={crop.width}:{crop.height}:{crop.x}:{crop.y}")
        # yuv420p needs even dimensions (a camera may send an odd width), and JPEG frames are
        # full-range colour: convert to the limited range every browser and player expects, or
        # the file comes out as yuvj420p.
        filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2:out_range=tv")
        filters.append("format=yuv420p")
        return [
            *_nice_prefix(),
            str(self.ffmpeg),
            "-hide_banner",
            "-nostats",
            "-loglevel", "error",
            "-y",
            "-threads", "1",
            "-f", "image2pipe",
            "-c:v", "mjpeg",
            "-framerate", str(fps),
            "-i", "pipe:0",
            "-filter_threads", "1",
            "-vf", ",".join(filters),
            "-c:v", "libx264",
            "-preset", self.preset,
            "-crf", str(self.crf),
            "-pix_fmt", "yuv420p",
            "-threads", "1",
            "-r", str(fps),
            "-movflags", "+faststart",
            "-an",
            str(out),
        ]  # fmt: skip

    def encode(
        self,
        frames: Sequence[Frame],
        *,
        start: datetime,
        end: datetime,
        fps: int,
        crop: Crop | None,
        destination: Path,
    ) -> EncodedClip:
        if not frames:
            raise ClipEncodingError("No camera frames were received for this moment.")
        plan = plan_frames([frame.received_at for frame in frames], start=start, end=end, fps=fps)

        sizes = {jpeg_dimensions(frame.jpeg) for frame in frames}
        first_size = jpeg_dimensions(frames[0].jpeg)
        normalise = first_size if len(sizes) > 1 and first_size is not None else None
        command = self.command(fps=fps, crop=crop, size=normalise, out=destination)

        try:
            process = subprocess.Popen(  # noqa: S603 - a fixed argument list, no shell
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                **_low_priority(),  # type: ignore[call-overload]
            )
        except OSError as exc:
            raise EncoderUnavailableError(f"ffmpeg could not be started: {exc}") from exc

        # Drain stderr on its own thread: a full pipe would otherwise stall ffmpeg mid-encode
        # while this thread is still writing frames into it.
        errors: list[bytes] = []
        reader = threading.Thread(
            target=lambda: errors.append(process.stderr.read() if process.stderr else b""),
            daemon=True,
        )
        reader.start()
        broken = False
        try:
            assert process.stdin is not None  # noqa: S101 - stdin=PIPE above
            for index in plan.indices:
                process.stdin.write(frames[index].jpeg)
        except (BrokenPipeError, OSError):
            broken = True  # ffmpeg stopped reading: its stderr says why
        finally:
            if process.stdin is not None:
                try:
                    process.stdin.close()
                except OSError:
                    broken = True
        try:
            process.wait(timeout=self.timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.wait()
            reader.join(timeout=5)
            destination.unlink(missing_ok=True)
            raise ClipEncodingError(
                f"Encoding took longer than {self.timeout_seconds:.0f} s and was stopped."
            ) from exc
        reader.join(timeout=5)

        message = b"".join(errors).decode(errors="replace").strip()
        if process.returncode != 0 or broken:
            destination.unlink(missing_ok=True)
            detail = message.splitlines()[-1] if message else f"exit code {process.returncode}"
            raise ClipEncodingError(f"ffmpeg could not encode the clip: {detail}"[:MAX_REASON])
        if not destination.is_file() or destination.stat().st_size == 0:
            destination.unlink(missing_ok=True)
            raise ClipEncodingError("ffmpeg finished without writing a video.")
        return EncodedClip(
            started_at=plan.start,
            ended_at=plan.end,
            duration_seconds=plan.duration_seconds,
            frames=len(plan.indices),
            fps=fps,
        )
