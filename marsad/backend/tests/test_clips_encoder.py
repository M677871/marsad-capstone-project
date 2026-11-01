"""The evidence-clip encoder against the real ffmpeg binary, probed independently of the encoder.

What a browser needs is checked from the outside: the file's own stream description (codec,
pixel format, size, frame rate), a decode of every single frame, and the MP4 box order that
lets playback start before the whole file has arrived (faststart).
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.features.proctoring.clips.services.clip_window import plan_frames
from app.features.proctoring.clips.services.ffmpeg_encoder import (
    FfmpegClipEncoder,
    check_ffmpeg,
    find_ffmpeg,
)
from app.features.proctoring.clips.services.ports import (
    ClipEncodingError,
    Crop,
    EncoderUnavailableError,
    Frame,
)
from tests.clip_probe import FFMPEG, probe
from tests.fake_inference import room_jpeg

T0 = datetime(2026, 10, 6, 9, 30, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def frames_at(seconds: list[float], *, phone_from: float | None = None) -> list[Frame]:
    return [
        Frame(
            received_at=at(second),
            jpeg=room_jpeg(
                "alice",
                phone=phone_from is not None and second >= phone_from,
                shade=int(second * 7),
            ),
        )
        for second in seconds
    ]


@pytest.fixture
def encoder() -> FfmpegClipEncoder:
    return FfmpegClipEncoder(FFMPEG, preset="veryfast", crf=28, timeout_seconds=60)


def test_the_bundled_ffmpeg_can_write_h264() -> None:
    assert "ffmpeg version" in check_ffmpeg(FFMPEG)


def test_a_clip_is_browser_playable_h264_of_the_planned_length(
    encoder: FfmpegClipEncoder, tmp_path: Path
) -> None:
    # A camera at an irregular ~2 fps, as the camera page really delivers.
    seconds = [0.0, 0.4, 1.1, 1.5, 2.2, 2.6, 3.4, 3.9, 4.5, 5.2, 5.6, 6.3, 7.0, 7.4, 8.1, 8.6, 9.3]
    frames = frames_at(seconds, phone_from=5.0)
    out = tmp_path / "clip.mp4"

    encoded = encoder.encode(frames, start=at(0), end=at(10), fps=5, crop=None, destination=out)

    plan = plan_frames([f.received_at for f in frames], start=at(0), end=at(10), fps=5)
    found = probe(out)
    assert found.codec == "h264"
    assert found.pixel_format == "yuv420p"
    assert (found.width, found.height) == (960, 640)
    assert found.fps == 5
    assert found.faststart, "the index must come first so a browser can start and seek at once"
    assert found.frames == len(plan.indices) == 50, "a constant 5 fps over 10 s"
    assert found.duration == pytest.approx(10.0, abs=0.25)
    assert encoded.duration_seconds == pytest.approx(10.0)
    assert (encoded.started_at, encoded.ended_at) == (at(0), at(10))


def test_a_zone_clip_is_cropped_to_the_seat(encoder: FfmpegClipEncoder, tmp_path: Path) -> None:
    frames = frames_at([0.0, 0.5, 1.0, 1.5, 2.0])
    out = tmp_path / "zone.mp4"
    encoder.encode(
        frames,
        start=at(0),
        end=at(2.5),
        fps=4,
        crop=Crop(x=320, y=20, width=320, height=600),
        destination=out,
    )
    found = probe(out)
    assert (found.width, found.height) == (320, 600), "the seat and its margin, not the room"
    assert found.codec == "h264"
    assert found.pixel_format == "yuv420p"
    assert found.frames == 10


def test_a_frame_of_another_size_does_not_break_the_clip(
    encoder: FfmpegClipEncoder, tmp_path: Path
) -> None:
    from io import BytesIO

    from PIL import Image

    small = BytesIO()
    Image.new("RGB", (480, 320), (90, 90, 90)).save(small, "JPEG")
    frames = [*frames_at([0.0, 0.5]), Frame(received_at=at(1.0), jpeg=small.getvalue())]
    out = tmp_path / "mixed.mp4"
    encoder.encode(frames, start=at(0), end=at(1.5), fps=4, crop=None, destination=out)
    found = probe(out)
    assert (found.width, found.height) == (960, 640), "every frame scaled to the first one's size"


def test_frames_that_are_not_images_fail_with_a_reason_and_leave_no_file(
    encoder: FfmpegClipEncoder, tmp_path: Path
) -> None:
    frames = [Frame(received_at=at(s), jpeg=b"room:alice+phone") for s in (0.0, 0.5, 1.0)]
    out = tmp_path / "broken.mp4"
    with pytest.raises(ClipEncodingError, match="ffmpeg could not encode the clip"):
        encoder.encode(frames, start=at(0), end=at(1.5), fps=5, crop=None, destination=out)
    assert not out.exists(), "a failed clip leaves nothing on disk"


def test_no_frames_is_a_failure_not_an_empty_video(
    encoder: FfmpegClipEncoder, tmp_path: Path
) -> None:
    with pytest.raises(ClipEncodingError, match="No camera frames"):
        encoder.encode([], start=at(0), end=at(1), fps=5, crop=None, destination=tmp_path / "x.mp4")


def test_a_missing_ffmpeg_fails_loudly_and_names_the_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", None)  # as if it were not installed
    with pytest.raises(EncoderUnavailableError, match=r"imageio-ffmpeg.*CLIP_FFMPEG_PATH"):
        find_ffmpeg()


def test_a_configured_ffmpeg_path_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    with pytest.raises(EncoderUnavailableError, match="CLIP_FFMPEG_PATH"):
        find_ffmpeg(tmp_path / "no-ffmpeg-here.exe")


def test_a_binary_without_libx264_is_refused(tmp_path: Path) -> None:
    # The Python interpreter runs, but is not an H.264 encoder.
    with pytest.raises(EncoderUnavailableError, match="libx264"):
        check_ffmpeg(Path(sys.executable))


# -- the clip settings ---------------------------------------------------------------------------


def test_blank_clip_paths_mean_the_defaults_not_the_current_directory() -> None:
    from app.core.config import BACKEND_DIR
    from tests.conftest import make_settings

    # As copied from .env.example: an empty value must not become Path(".").
    settings = make_settings(clip_ffmpeg_path="", clip_storage_dir="")
    assert settings.clip_ffmpeg_path is None
    assert settings.clip_storage_dir == BACKEND_DIR / "var" / "clips"


def test_a_relative_clip_folder_is_anchored_to_the_backend_not_the_working_directory(
    tmp_path: Path,
) -> None:
    from app.core.config import BACKEND_DIR
    from tests.conftest import make_settings

    assert make_settings(clip_storage_dir="elsewhere/clips").clip_storage_dir == (
        BACKEND_DIR / "elsewhere" / "clips"
    )
    assert make_settings(clip_storage_dir=str(tmp_path)).clip_storage_dir == tmp_path


def test_a_cap_too_short_for_the_pre_and_post_roll_is_refused() -> None:
    from pydantic import ValidationError

    from tests.conftest import make_settings

    with pytest.raises(ValidationError, match="CLIP_MAX_SECONDS"):
        make_settings(clip_pre_roll_seconds=5, clip_post_roll_seconds=5, clip_max_seconds=10)
