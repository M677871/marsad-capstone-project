from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.proctoring.clips.enums.clip_enums import ClipStatus
from app.features.proctoring.clips.models import ProctoringClip
from app.features.proctoring.clips.services import clip_service as service
from app.features.proctoring.clips.services.clip_recorder import ClipJob, ClipRecorder
from app.features.proctoring.clips.services.ports import (
    ClipEncoder,
    ClipError,
    ClipStorage,
    EncoderUnavailableError,
)
from app.features.proctoring.models import ExamSession
from app.features.proctoring.repositories import exam_repository
from app.shared.event_hub import Event, EventHub

logger = logging.getLogger("app.proctoring.clips")

SWEEP_SECONDS = 1.0


def publish_clip_state(hub: EventHub, exam: ExamSession, rows: list[ProctoringClip]) -> None:
    """Tell the instructor's page a clip changed: it reloads the events, which carry the clip."""
    for row in rows:
        hub.publish(
            Event(
                type="proctoring.clip",
                payload={
                    "exam_id": str(exam.id),
                    "event_id": str(row.event_id),
                    "clip_id": str(row.id),
                    "status": row.status.value,
                },
                section_ids=frozenset(exam.course_section_ids),
                university_id=exam.university_id,
            )
        )


class ClipWorker:
    def __init__(
        self,
        *,
        sessionmaker: async_sessionmaker[AsyncSession],
        recorder: ClipRecorder,
        encoder: ClipEncoder | None,
        encoder_problem: str | None,
        storage: ClipStorage,
        hub: EventHub,
        work_dir: Path,
        fps: int,
        clock: Callable[[], datetime],
    ) -> None:
        self.sessionmaker = sessionmaker
        self.recorder = recorder
        self.encoder = encoder
        self.encoder_problem = encoder_problem
        self.storage = storage
        self.hub = hub
        self.work_dir = work_dir
        self.fps = fps
        self.clock = clock
        self.queue: asyncio.Queue[ClipJob] = asyncio.Queue()
        recorder.attach(self.submit)

    def submit(self, job: ClipJob) -> None:
        """Called by the recorder, on the event loop."""
        self.queue.put_nowait(job)

    async def run(self, stop: asyncio.Event) -> None:
        """Encode until stopped."""
        while not stop.is_set():
            try:
                job = await asyncio.wait_for(self.queue.get(), timeout=SWEEP_SECONDS)
            except TimeoutError:
                self.recorder.sweep(self.clock())
                continue
            try:
                await self.process(job)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("evidence clip worker failed on one clip")
            self.recorder.sweep(self.clock())

    async def drain(self) -> None:
        """Encode everything queued now (tests, and the live check's teardown)."""
        while not self.queue.empty():
            await self.process(self.queue.get_nowait())

    def abandon(self) -> list[uuid.UUID]:
        """Shutting down: every recording still queued or collecting frames, now given up."""
        abandoned: list[uuid.UUID] = []
        while not self.queue.empty():
            abandoned.append(self.queue.get_nowait().recording_id)
        abandoned += [recording.id for recording in self.recorder.abandon_all()]
        return abandoned

    async def process(self, job: ClipJob) -> ClipStatus:
        if self.encoder is None:
            return await self._fail(job, self.encoder_problem or "ffmpeg is not available.")
        self.work_dir.mkdir(parents=True, exist_ok=True)
        staging = self.work_dir / f"{job.recording_id.hex}.mp4"
        try:
            encoded = await asyncio.to_thread(
                self.encoder.encode,
                job.frames,
                start=job.start,
                end=job.end,
                fps=self.fps,
                crop=job.crop,
                destination=staging,
            )
        except EncoderUnavailableError as exc:
            logger.error("evidence clips cannot be encoded: %s", exc)
            return await self._fail(job, str(exc))
        except ClipError as exc:
            return await self._fail(job, str(exc))
        except Exception:
            staging.unlink(missing_ok=True)
            logger.exception("unexpected error while encoding an evidence clip")
            return await self._fail(
                job, "The clip could not be encoded because of an internal error."
            )

        key = self.storage.new_key()
        try:
            size = await asyncio.to_thread(self.storage.save, key, staging)
        except (OSError, ClipError) as exc:
            staging.unlink(missing_ok=True)
            return await self._fail(job, f"The clip could not be stored: {type(exc).__name__}.")

        async with self.sessionmaker() as session:
            rows = await service.finish(session, job, key=key, size=size, encoded=encoded)
            exam = await exam_repository.get(session, job.exam_id)
            await session.commit()
        if not rows:
            await asyncio.to_thread(self.storage.delete, key)
            return ClipStatus.FAILED
        if exam is not None:
            publish_clip_state(self.hub, exam, rows)
        return ClipStatus.READY

    async def _fail(self, job: ClipJob, reason: str) -> ClipStatus:
        async with self.sessionmaker() as session:
            rows = await service.fail(session, job.recording_id, reason)
            exam = await exam_repository.get(session, job.exam_id)
            await session.commit()
        if exam is not None and rows:
            publish_clip_state(self.hub, exam, rows)
        return ClipStatus.FAILED


async def run_purge(
    sessionmaker: async_sessionmaker[AsyncSession],
    storage: ClipStorage,
    *,
    clock: Callable[[], datetime],
    interval_seconds: float,
    stop: asyncio.Event,
) -> None:
    """The scheduled retention purge."""
    while not stop.is_set():
        try:
            async with sessionmaker() as session:
                result = await service.purge_due(session, storage, now=clock())
                await session.commit()
            if result.clips:
                logger.info(
                    "clip retention: %d clip(s) expired, %d file(s) deleted",
                    result.clips,
                    result.files,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("clip retention purge failed")
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
