"""From events and frames to clips that need encoding, in memory only.

The recorder sits beside the live proctoring pipeline and never slows it down. Every call here
is a few list operations on the event loop: no I/O, no database, no encoding.

    frame(...)          -> into the camera's ring buffer, and into any recording still open
    event_opened(...)   -> open a recording (seeded from the buffer), or join an overlapping one
    event_closed(...)   -> the condition cleared: the recording now knows when it ends
    flag(...)           -> "Flag incident": the press itself is the moment
    camera_closed(...)  -> the camera left: finish whatever it was recording with what arrived

A recording is finished — handed to the encoder as a `ClipJob` — when every frame it needs has
arrived: every moment has cleared and its post-roll has passed, or the hard cap is reached. If
the camera leaves first, the clip is finished early with what arrived, and says so.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.core.enums import ClipScope, ProctoringEventType
from app.features.proctoring.clips.services.clip_window import (
    Box,
    ClipPolicy,
    Moment,
    Window,
    can_join,
    crop_for,
    jpeg_dimensions,
    window_for,
)
from app.features.proctoring.clips.services.frame_buffer import FrameBuffers
from app.features.proctoring.clips.services.ports import Crop, Frame

logger = logging.getLogger("app.proctoring.clips")

#: A recording whose camera has sent nothing for this long past its deadline is finished by the
#: sweep with what it has, instead of waiting for frames that are not coming.
SWEEP_GRACE = timedelta(seconds=2)

CAMERA_STOPPED = "The camera stopped before the moment was over, so the clip ends early."
CAMERA_QUIET = "No frames arrived after the camera went quiet, so the clip ends early."
MEMORY_LIMIT = "Recording stopped early: the clip reached its memory limit."


@dataclass
class Recording:
    id: uuid.UUID
    exam_id: uuid.UUID
    camera_id: str
    #: None for an unattributed detection or a whole-camera flag.
    student_id: uuid.UUID | None
    #: The seat zone when the recording opened, for a zone crop; None means the full frame.
    zone: Box | None
    moments: dict[uuid.UUID, Moment] = field(default_factory=dict)
    frames: list[Frame] = field(default_factory=list)
    bytes: int = 0
    #: The newest frame this camera sent while the recording was open — kept or not. When it is
    #: at or past the deadline, the camera covered the whole clip.
    seen_until: datetime | None = None
    #: Why it stopped before its planned end, if it did. Shown with the clip, never hidden.
    note: str | None = None

    def window(self, policy: ClipPolicy) -> Window:
        return window_for(list(self.moments.values()), policy)

    def add(self, frame: Frame) -> None:
        self.frames.append(frame)
        self.bytes += frame.size
        self.saw(frame.received_at)

    def saw(self, instant: datetime) -> None:
        if self.seen_until is None or instant > self.seen_until:
            self.seen_until = instant

    def covered(self, instant: datetime) -> bool:
        return self.seen_until is not None and self.seen_until >= instant


@dataclass(frozen=True)
class ClipJob:
    """Everything the encoder needs, frozen: safe to hand to a worker thread."""

    recording_id: uuid.UUID
    exam_id: uuid.UUID
    camera_id: str
    scope: ClipScope
    moments: tuple[Moment, ...]
    frames: tuple[Frame, ...]
    start: datetime
    end: datetime
    crop: Crop | None
    note: str | None = None


class ClipRecorder:
    def __init__(
        self,
        buffers: FrameBuffers,
        policy: ClipPolicy,
        *,
        max_bytes: int,
        submit: Callable[[ClipJob], None] | None = None,
    ) -> None:
        self.buffers = buffers
        self.policy = policy
        self.max_bytes = max_bytes
        self._submit = submit
        self._open: dict[uuid.UUID, Recording] = {}

    def attach(self, submit: Callable[[ClipJob], None]) -> None:
        """Where finished recordings go: the encode worker, or a test."""
        self._submit = submit

    # -- what the live pipeline calls ------------------------------------------------------------

    def frame(self, exam_id: uuid.UUID, camera_id: str, jpeg: bytes, received_at: datetime) -> None:
        """One frame from one exam camera. A few list operations per open recording."""
        buffer = self.buffers.for_camera(exam_id, camera_id)
        buffer.append(Frame(received_at=received_at, jpeg=jpeg))
        frame = buffer.latest()
        assert frame is not None  # noqa: S101 - just appended
        for recording in self._recordings_on(exam_id, camera_id):
            window = recording.window(self.policy)
            if frame.received_at <= window.deadline:
                recording.add(frame)
                if recording.bytes > self.max_bytes:
                    recording.note = MEMORY_LIMIT
                    self._finish(recording)
                    continue
            else:
                recording.saw(frame.received_at)
            if window.is_due(frame.received_at):
                self._finish(recording)

    def event_opened(
        self,
        *,
        exam_id: uuid.UUID,
        camera_id: str,
        event_id: uuid.UUID,
        event_type: str,
        student_id: uuid.UUID | None,
        began_at: datetime,
        zone: Box | None,
    ) -> Recording:
        """A proctoring event was just created and announced. Start (or extend) its clip."""
        moment = Moment(event_id=event_id, event_type=event_type, began_at=began_at)
        return self._place(exam_id, camera_id, student_id, zone, moment)

    def event_closed(
        self,
        *,
        exam_id: uuid.UUID,
        student_id: uuid.UUID | None,
        event_type: str,
        cleared_at: datetime,
        now: datetime,
    ) -> None:
        """The watcher reports a condition over. It speaks in (student, type), as the event does."""
        for recording in [r for r in self._open.values() if r.exam_id == exam_id]:
            if recording.student_id != student_id:
                continue
            changed = False
            for event_id, moment in list(recording.moments.items()):
                if moment.event_type == event_type and moment.cleared_at is None:
                    recording.moments[event_id] = Moment(
                        event_id=moment.event_id,
                        event_type=moment.event_type,
                        began_at=moment.began_at,
                        cleared_at=max(cleared_at, moment.began_at),
                    )
                    changed = True
            window = recording.window(self.policy)
            if changed and window.is_due(now) and recording.covered(window.deadline):
                self._finish(recording)

    def flag(
        self,
        *,
        exam_id: uuid.UUID,
        camera_id: str,
        event_id: uuid.UUID,
        student_id: uuid.UUID | None,
        zone: Box | None,
        at: datetime,
    ) -> Recording:
        """An instructor pressed "Flag incident": pre-roll before the press, post-roll after."""
        moment = Moment(
            event_id=event_id,
            event_type=ProctoringEventType.INSTRUCTOR_FLAG.value,
            began_at=at,
            cleared_at=at,
        )
        return self._place(exam_id, camera_id, student_id, zone, moment)

    def camera_closed(self, exam_id: uuid.UUID, camera_id: str) -> None:
        """The camera disconnected or the exam ended: no more frames are coming from it."""
        for recording in self._recordings_on(exam_id, camera_id):
            if not recording.covered(recording.window(self.policy).deadline):
                recording.note = recording.note or CAMERA_STOPPED
            self._finish(recording)
        self.buffers.drop(exam_id, camera_id)

    def sweep(self, now: datetime) -> None:
        """Finish recordings whose camera went quiet well past their deadline."""
        for recording in list(self._open.values()):
            deadline = recording.window(self.policy).deadline
            if now < deadline + SWEEP_GRACE:
                continue
            if not recording.covered(deadline):
                recording.note = recording.note or CAMERA_QUIET
            self._finish(recording)

    def latest_frame_time(self, exam_id: uuid.UUID, camera_id: str) -> datetime | None:
        """When this camera last sent a frame, if it is streaming at all."""
        buffer = self.buffers.get(exam_id, camera_id)
        latest = buffer.latest() if buffer is not None else None
        return latest.received_at if latest is not None else None

    def open_recordings(self) -> list[Recording]:
        return list(self._open.values())

    def abandon_all(self) -> list[Recording]:
        """Shutting down: these will never be encoded. The caller marks their rows failed."""
        abandoned = list(self._open.values())
        self._open.clear()
        return abandoned

    # -- internals -------------------------------------------------------------------------------

    def _recordings_on(self, exam_id: uuid.UUID, camera_id: str) -> list[Recording]:
        return [
            recording
            for recording in self._open.values()
            if recording.exam_id == exam_id and recording.camera_id == camera_id
        ]

    def _place(
        self,
        exam_id: uuid.UUID,
        camera_id: str,
        student_id: uuid.UUID | None,
        zone: Box | None,
        moment: Moment,
    ) -> Recording:
        # Overlapping moments of the same student on the same camera share one clip (the brief).
        for recording in self._recordings_on(exam_id, camera_id):
            if recording.student_id == student_id and can_join(
                list(recording.moments.values()), moment, self.policy
            ):
                self._join(recording, moment)
                return recording

        cropped = self.policy.scope is ClipScope.ZONE and student_id is not None
        recording = Recording(
            id=uuid.uuid4(),
            exam_id=exam_id,
            camera_id=camera_id,
            student_id=student_id,
            zone=zone if cropped else None,
        )
        recording.moments[moment.event_id] = moment
        start = recording.window(self.policy).start
        for frame in self.buffers.for_camera(exam_id, camera_id).covering(start):
            recording.add(frame)
        self._open[recording.id] = recording
        self._finish_if_due(recording)
        return recording

    def _join(self, recording: Recording, moment: Moment) -> None:
        before = recording.window(self.policy).start
        recording.moments[moment.event_id] = moment
        after = recording.window(self.policy).start
        if after < before:
            # The newcomer began earlier (a long threshold, like face-not-visible): back-fill its
            # pre-roll from the buffer, which by construction still reaches that far back.
            first_held = recording.frames[0].received_at if recording.frames else None
            buffer = self.buffers.for_camera(recording.exam_id, recording.camera_id)
            earlier = [
                frame
                for frame in buffer.covering(after)
                if first_held is None or frame.received_at < first_held
            ]
            recording.frames[:0] = earlier
            recording.bytes += sum(frame.size for frame in earlier)
        self._finish_if_due(recording)

    def _finish_if_due(self, recording: Recording) -> None:
        deadline = recording.window(self.policy).deadline
        if recording.covered(deadline):
            self._finish(recording)

    def _finish(self, recording: Recording) -> None:
        if self._open.pop(recording.id, None) is None:
            return
        window = recording.window(self.policy)
        deadline = window.deadline
        frames = tuple(frame for frame in recording.frames if frame.received_at <= deadline)
        end = deadline
        if frames and not recording.covered(deadline):
            # The camera stopped first: end one frame after the last picture rather than hold it
            # over time nobody filmed.
            step = timedelta(seconds=1 / self.policy.fps)
            end = min(deadline, frames[-1].received_at + step)
        crop = None
        if recording.zone is not None and frames:
            size = jpeg_dimensions(frames[0].jpeg)
            if size is not None:
                crop = crop_for(
                    recording.zone,
                    frame_width=size[0],
                    frame_height=size[1],
                    margin=self.policy.zone_margin,
                )
        job = ClipJob(
            recording_id=recording.id,
            exam_id=recording.exam_id,
            camera_id=recording.camera_id,
            scope=ClipScope.ZONE if crop is not None else ClipScope.FULL,
            moments=tuple(recording.moments.values()),
            frames=frames,
            start=window.start,
            end=end,
            crop=crop,
            note=recording.note,
        )
        if self._submit is None:
            logger.warning("a finished clip had no encoder attached and was dropped")
            return
        self._submit(job)
