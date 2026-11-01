"""A flag's clip through the real camera socket: frames in, a cropped H.264 clip out.

Real JPEG frames go into `/ws/camera`; the stub pool reads what each frame shows from a comment
inside it (tests/fake_inference.py), so the seat is placed, the phone appears in it, and the
event fires exactly as with the real models. Times here are the socket's own receive times, so
the clip settings are shrunk to fractions of a second.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.features.proctoring.clips.models import ProctoringClip
from app.models import Course, CourseSection
from tests.clip_probe import probe
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool, photo, room_jpeg
from tests.fake_sis import FakeSIS

NOW = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)


@pytest.fixture
async def invigilating(fake_sis: FakeSIS, tmp_path: Path) -> AsyncIterator[Api]:
    settings = make_settings(
        proctor_multiple_persons_seconds=0.01,
        proctor_phone_seconds=0.01,
        proctor_cooldown_seconds=0.0,
        clip_storage_dir=tmp_path / "clips",
        clip_pre_roll_seconds=0.3,
        clip_post_roll_seconds=0.3,
        clip_max_seconds=1.5,
        clip_fps=10,
    )
    async for context in build_api(settings, fake_sis, now=NOW, pooled=False):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


@pytest.fixture
def hall(invigilating: Api) -> Iterator[TestClient]:
    with TestClient(invigilating.app) as client:
        yield client


async def exam_with_alice(api: Api) -> tuple[str, str]:
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        assert course is not None
        sections = list(
            await session.scalars(
                select(CourseSection.id).where(CourseSection.course_id == course.id)
            )
        )
    started = await api.client.post(
        "/api/exams",
        json={"section_ids": [str(s) for s in sections], "duration_minutes": 120},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert started.status_code == 201, started.text
    student = started.json()["students"][0]["student_id"]
    enrolled = await api.client.post(
        f"/api/students/{student}/face-enrollment",
        files=[("photos", (f"c{i}.jpg", photo("alice", i), "image/jpeg")) for i in range(3)],
        headers=bearer(api.sis.director_token()),
    )
    assert enrolled.status_code == 201, enrolled.text
    return started.json()["exam"]["id"], student


@contextlib.contextmanager
def exam_camera(client: TestClient, api: Api, exam_id: str) -> Iterator[Any]:
    with client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "auth", "token": api.sis.instructor_token("I1")})
        socket.send_json({"type": "bind", "session_id": exam_id, "session_kind": "exam"})
        assert socket.receive_json()["type"] == "bound"
        yield socket


def stream_for(socket: Any, seconds: float, *, phone: bool) -> None:
    started = time.monotonic()
    shade = 0
    while time.monotonic() - started < seconds:
        socket.send_bytes(room_jpeg("alice", phone=phone, shade=shade))
        assert socket.receive_json()["processed"] is True
        shade += 1
        time.sleep(0.03)


def test_a_phone_in_a_seat_becomes_a_clip_of_that_seat(hall: TestClient, invigilating: Any) -> None:
    api = invigilating
    loop = asyncio.get_event_loop()
    exam_id, student = loop.run_until_complete(exam_with_alice(api))
    headers = bearer(api.sis.instructor_token("I1"))

    published: list[str] = []
    hub = api.app.state.event_hub
    original = hub.publish
    hub.publish = lambda event: (published.append(event.type), original(event))[1]  # type: ignore[method-assign]
    try:
        with exam_camera(hall, api, exam_id) as socket:  # pre-attendance places alice's seat
            stream_for(socket, 0.2, phone=False)
        closed = loop.run_until_complete(
            api.client.post(f"/api/exams/{exam_id}/close-grace", headers=headers)
        )
        assert closed.status_code == 200, closed.text
        with exam_camera(hall, api, exam_id) as socket:
            stream_for(socket, 0.8, phone=False)  # the buffer fills: this is the pre-roll
            stream_for(socket, 2.2, phone=True)  # the phone stays: the 1.5 s cap ends the clip
    finally:
        hub.publish = original  # type: ignore[method-assign]

    # The alert went out first; the clip attached after it.
    assert "proctoring.event" in published
    assert "proctoring.clip" in published
    assert published.index("proctoring.event") < published.index("proctoring.clip")

    loop.run_until_complete(api.app.state.clips.worker.drain())
    [event] = loop.run_until_complete(
        api.client.get(f"/api/exams/{exam_id}/events", headers=headers)
    ).json()
    assert event["event_type"] == "phone_detected"
    assert event["student_id"] == student
    clip = event["clip"]
    assert clip["status"] == "ready", clip
    assert clip["scope"] == "zone"
    assert clip["duration_seconds"] == pytest.approx(1.5, abs=0.11), "pre-roll + action, capped"
    assert clip["marker_seconds"] == pytest.approx(0.3, abs=0.11), (
        "the phone appears after the pre-roll"
    )

    async def stored_file() -> Path:
        async with api.app.state.db.sessionmaker() as session:
            row = await session.get(ProctoringClip, uuid.UUID(clip["id"]))
        assert row is not None
        assert row.storage_key is not None
        path: Path = api.app.state.clips.storage.root / row.storage_key
        return path

    found = probe(loop.run_until_complete(stored_file()))
    assert found.codec == "h264"
    assert found.pixel_format == "yuv420p"
    assert found.faststart
    # SEAT_BODY (400, 200)-(560, 560) plus half its size each side, clamped to the 960 x 640 frame.
    assert (found.width, found.height) == (320, 620), "the seat, not the room"
    assert found.duration == pytest.approx(clip["duration_seconds"], abs=0.11)
