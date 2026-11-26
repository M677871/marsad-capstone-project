from __future__ import annotations

import uuid
from collections import deque
from datetime import datetime, timedelta

from app.features.proctoring.clips.services.ports import Frame


class RingFrameBuffer:
    """`FrameBuffer` for one camera: a deque bounded by age and by bytes."""

    def __init__(self, *, horizon: timedelta, max_bytes: int) -> None:
        if horizon <= timedelta(0) or max_bytes <= 0:
            raise ValueError("a frame buffer needs a positive horizon and size")
        self.horizon = horizon
        self.max_bytes = max_bytes
        self._frames: deque[Frame] = deque()
        self._bytes = 0
        self.evicted_for_memory = 0

    def append(self, frame: Frame) -> None:
        last = self._frames[-1] if self._frames else None
        if last is not None and frame.received_at < last.received_at:
            frame = Frame(received_at=last.received_at, jpeg=frame.jpeg)
        self._frames.append(frame)
        self._bytes += frame.size

        oldest_allowed = frame.received_at - self.horizon
        while self._frames and self._frames[0].received_at < oldest_allowed:
            self._bytes -= self._frames.popleft().size
        while self._bytes > self.max_bytes and len(self._frames) > 1:
            self._bytes -= self._frames.popleft().size
            self.evicted_for_memory += 1

    def covering(self, start: datetime) -> list[Frame]:
        frames = list(self._frames)
        first = 0
        for index, frame in enumerate(frames):
            if frame.received_at <= start:
                first = index
            else:
                break
        return frames[first:]

    def latest(self) -> Frame | None:
        return self._frames[-1] if self._frames else None

    def clear(self) -> None:
        self._frames.clear()
        self._bytes = 0

    @property
    def bytes(self) -> int:
        return self._bytes

    def __len__(self) -> int:
        return len(self._frames)


class FrameBuffers:
    """One buffer per (exam, camera), created on a camera's first frame, dropped when it leaves."""

    def __init__(self, *, horizon: timedelta, max_bytes: int) -> None:
        self.horizon = horizon
        self.max_bytes = max_bytes
        self._buffers: dict[tuple[uuid.UUID, str], RingFrameBuffer] = {}

    def for_camera(self, exam_id: uuid.UUID, camera_id: str) -> RingFrameBuffer:
        key = (exam_id, camera_id)
        buffer = self._buffers.get(key)
        if buffer is None:
            buffer = RingFrameBuffer(horizon=self.horizon, max_bytes=self.max_bytes)
            self._buffers[key] = buffer
        return buffer

    def get(self, exam_id: uuid.UUID, camera_id: str) -> RingFrameBuffer | None:
        return self._buffers.get((exam_id, camera_id))

    def drop(self, exam_id: uuid.UUID, camera_id: str) -> None:
        buffer = self._buffers.pop((exam_id, camera_id), None)
        if buffer is not None:
            buffer.clear()

    def cameras(self, exam_id: uuid.UUID) -> list[str]:
        return sorted(camera for exam, camera in self._buffers if exam == exam_id)

    def __len__(self) -> int:
        return len(self._buffers)
