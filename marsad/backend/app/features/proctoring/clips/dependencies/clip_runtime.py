"""The composition of evidence clips: the one place that picks the implementations.

`build_clip_runtime` wires `RingFrameBuffer`s, `FfmpegClipEncoder` and `LocalClipStorage` behind
the ports, and the result lives on `app.state.clips`. Swapping storage for S3/MinIO, or the
encoder for another, is a change here and nowhere else.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.realtime.hub import EventHub
from app.features.proctoring.clips.jobs.clip_worker import ClipWorker
from app.features.proctoring.clips.repositories.clip_file_storage import LocalClipStorage
from app.features.proctoring.clips.services.clip_recorder import ClipRecorder
from app.features.proctoring.clips.services.clip_window import ClipPolicy, Retention, buffer_horizon
from app.features.proctoring.clips.services.ffmpeg_encoder import (
    FfmpegClipEncoder,
    check_ffmpeg,
    find_ffmpeg,
)
from app.features.proctoring.clips.services.frame_buffer import FrameBuffers
from app.features.proctoring.clips.services.ports import ClipStorage, EncoderUnavailableError

logger = logging.getLogger("app.proctoring.clips")


@dataclass
class ClipRuntime:
    enabled: bool
    policy: ClipPolicy
    retention: Retention
    buffers: FrameBuffers
    recorder: ClipRecorder
    storage: ClipStorage
    worker: ClipWorker
    sessionmaker: async_sessionmaker[AsyncSession]
    hub: EventHub
    #: Why clips cannot be encoded, when they cannot (no ffmpeg, or one without libx264).
    encoder_problem: str | None = None

    @property
    def encoder_available(self) -> bool:
        return self.worker.encoder is not None

    def verify_encoder(self) -> None:
        """At startup: prove ffmpeg runs and has libx264, and say loudly if it does not."""
        if not self.enabled or self.worker.encoder is None:
            if self.enabled and self.encoder_problem:
                logger.error(
                    "evidence clips are ON but cannot be encoded: %s", self.encoder_problem
                )
            return
        encoder = self.worker.encoder
        assert isinstance(encoder, FfmpegClipEncoder)  # noqa: S101 - built below
        try:
            version = check_ffmpeg(encoder.ffmpeg)
        except EncoderUnavailableError as exc:
            self.encoder_problem = str(exc)
            self.worker.encoder = None
            self.worker.encoder_problem = self.encoder_problem
            logger.error("evidence clips are ON but cannot be encoded: %s", exc)
            return
        logger.info("evidence clips: %s", version)


def build_clip_runtime(
    settings: Settings,
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    hub: EventHub,
    clock: Callable[[], datetime],
) -> ClipRuntime:
    policy = ClipPolicy.from_settings(settings)
    horizon = buffer_horizon(
        policy,
        longest_persistence=max(
            settings.proctor_face_not_visible_seconds,
            settings.proctor_multiple_persons_seconds,
            settings.proctor_phone_seconds,
        ),
        margin=settings.clip_buffer_margin_seconds,
    )
    max_bytes = settings.clip_buffer_max_megabytes * 1024 * 1024
    buffers = FrameBuffers(horizon=horizon, max_bytes=max_bytes)
    recorder = ClipRecorder(buffers, policy, max_bytes=max_bytes)
    storage = LocalClipStorage(settings.clip_storage_dir)

    encoder: FfmpegClipEncoder | None = None
    problem: str | None = None
    if settings.clip_enabled:
        try:
            encoder = FfmpegClipEncoder(
                find_ffmpeg(settings.clip_ffmpeg_path),
                preset=settings.clip_encoder_preset,
                crf=settings.clip_encoder_crf,
                timeout_seconds=settings.clip_encode_timeout_seconds,
            )
        except EncoderUnavailableError as exc:
            problem = str(exc)

    worker = ClipWorker(
        sessionmaker=sessionmaker,
        recorder=recorder,
        encoder=encoder,
        encoder_problem=problem,
        storage=storage,
        hub=hub,
        work_dir=settings.clip_storage_dir / ".staging",
        fps=policy.fps,
        clock=clock,
    )
    return ClipRuntime(
        enabled=settings.clip_enabled,
        policy=policy,
        retention=Retention.from_settings(settings),
        buffers=buffers,
        recorder=recorder,
        storage=storage,
        worker=worker,
        sessionmaker=sessionmaker,
        hub=hub,
        encoder_problem=problem,
    )
