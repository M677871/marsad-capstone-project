"""Evidence clips through the API.

Who may watch a clip, HTTP ranges, the access log, how a review decides retention, the purge on
a frozen clock, "Flag incident", what happens when encoding fails, and the rule that evidence is
never pushed. Clips here are real MP4s made by the bundled ffmpeg, kept in a temporary folder.
"""

from __future__ import annotations

import asyncio
import inspect
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mrsad_ml import Durations
from sqlalchemy import func, select

from app.core.enums import (
    ClipScope,
    ClipStatus,
    ProctoringEventType,
    ProctoringReviewStatus,
    Role,
)
from app.core.notifications import templates
from app.features.proctoring.clips.jobs.clip_worker import run_purge
from app.features.proctoring.clips.models import ProctoringClip, ProctoringClipAccess
from app.features.proctoring.clips.services import clip_service
from app.features.proctoring.clips.services.ffmpeg_encoder import FfmpegClipEncoder, find_ffmpeg
from app.features.proctoring.clips.services.ports import ClipEncodingError, Frame
from app.models import CourseSection as Section
from app.models import (
    ExamSession,
    NotificationLog,
    ProctoringEvent,
    Student,
    University,
)
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool, room_jpeg
from tests.fake_sis import FakeSIS

NOW = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)
CAMERA = "user:USR-I1"
SEAT = (400.0, 200.0, 560.0, 560.0)


@pytest.fixture
async def api(fake_sis: FakeSIS, tmp_path: Path) -> AsyncIterator[Api]:
    settings = make_settings(clip_storage_dir=tmp_path / "clips")
    async for context in build_api(settings, fake_sis, now=NOW):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


@pytest.fixture
async def shared_hall(fake_sis: FakeSIS, tmp_path: Path) -> AsyncIterator[Api]:
    """S1 (Ian One's) and S3 (Ina Two's) sitting one exam together. Student 1 is moved off S3's
    roster first, so nobody sits two of the papers (which the exam would rightly refuse)."""
    fake_sis.data["rosters"]["S3"] = ["ST4"]
    settings = make_settings(clip_storage_dir=tmp_path / "clips")
    async for context in build_api(settings, fake_sis, now=NOW):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


def ian(api: Api) -> dict[str, str]:
    return bearer(api.sis.instructor_token("I1"))


def ina(api: Api) -> dict[str, str]:
    return bearer(api.sis.instructor_token("I2"))


def director(api: Api) -> dict[str, str]:
    return bearer(api.sis.director_token())


def a_student(api: Api) -> dict[str, str]:
    return bearer(api.sis.student_token(1))


async def section_ids(api: Api, *sis_ids: str) -> list[uuid.UUID]:
    async with api.app.state.db.sessionmaker() as session:
        found = {
            section.sis_section_id: section.id for section in await session.scalars(select(Section))
        }
    return [found[sis_id] for sis_id in sis_ids]


async def student(api: Api, number: str) -> uuid.UUID:
    async with api.app.state.db.sessionmaker() as session:
        found = await session.scalar(select(Student.id).where(Student.student_number == number))
    assert found is not None
    return found


async def start_exam(api: Api, *sis_sections: str, headers: dict[str, str]) -> uuid.UUID:
    started = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(s) for s in await section_ids(api, *sis_sections)],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
        headers=headers,
    )
    assert started.status_code == 201, started.text
    return uuid.UUID(started.json()["exam"]["id"])


async def an_event(
    api: Api, exam_id: uuid.UUID, student_id: uuid.UUID | None, *, at: datetime = NOW
) -> uuid.UUID:
    """What the watcher writes when a condition has held long enough."""
    async with api.app.state.db.sessionmaker() as session:
        event = ProctoringEvent(
            exam_session_id=exam_id,
            student_id=student_id,
            camera_id=CAMERA,
            event_type=ProctoringEventType.PHONE_DETECTED,
            confidence=0.81,
            timestamp=at,
            review_status=ProctoringReviewStatus.UNREVIEWED,
        )
        session.add(event)
        await session.commit()
        return event.id


def a_video(tmp_path: Path) -> tuple[Path, float]:
    """A real 4-second H.264 clip from real JPEG frames."""
    frames = [
        Frame(received_at=NOW + timedelta(seconds=i / 2), jpeg=room_jpeg("alice", shade=i))
        for i in range(8)
    ]
    out = tmp_path / f"{uuid.uuid4().hex}.mp4"
    encoded = FfmpegClipEncoder(find_ffmpeg()).encode(
        frames, start=NOW, end=NOW + timedelta(seconds=4), fps=5, crop=None, destination=out
    )
    return out, encoded.duration_seconds


async def a_ready_clip(
    api: Api,
    exam_id: uuid.UUID,
    event_id: uuid.UUID,
    tmp_path: Path,
    *,
    purge_after: datetime | None = None,
    key: str | None = None,
) -> ProctoringClip:
    storage = api.app.state.clips.storage
    if key is None:
        video, _ = a_video(tmp_path)
        key = storage.new_key()
        size = storage.save(key, video)
    else:
        size = storage.size(key)
    async with api.app.state.db.sessionmaker() as session:
        clip = ProctoringClip(
            event_id=event_id,
            exam_session_id=exam_id,
            recording_id=uuid.uuid4(),
            camera_id=CAMERA,
            scope=ClipScope.FULL,
            status=ClipStatus.READY,
            storage_key=key,
            started_at=NOW - timedelta(seconds=2),
            ended_at=NOW + timedelta(seconds=2),
            duration_seconds=4.0,
            marker_seconds=2.0,
            size_bytes=size,
            purge_after=purge_after or NOW + timedelta(days=90),
        )
        session.add(clip)
        await session.commit()
        return clip


def clip_path(exam_id: uuid.UUID, event_id: uuid.UUID) -> str:
    return f"/api/exams/{exam_id}/events/{event_id}/clip"


async def access_rows(api: Api) -> list[ProctoringClipAccess]:
    async with api.app.state.db.sessionmaker() as session:
        return list(
            await session.scalars(
                select(ProctoringClipAccess).order_by(ProctoringClipAccess.byte_start)
            )
        )


@pytest.fixture
async def flagged(api: Api, tmp_path: Path) -> dict[str, Any]:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    student_id = await student(api, "S001")
    event_id = await an_event(api, exam_id, student_id)
    clip = await a_ready_clip(api, exam_id, event_id, tmp_path)
    return {"exam": exam_id, "event": event_id, "clip": clip, "student": student_id}


# -- what the instructor sees ----------------------------------------------------------------------


async def test_a_clip_is_described_to_the_students_instructor(api: Api, flagged: Any) -> None:
    response = await api.client.get(clip_path(flagged["exam"], flagged["event"]), headers=ian(api))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ready"
    assert body["can_watch"] is True
    assert body["marker_seconds"] == 2.0
    assert body["duration_seconds"] == 4.0
    assert body["stream_path"] == clip_path(flagged["exam"], flagged["event"]) + "/stream"
    assert "storage_key" not in body, "the key is the server's business, never the browser's"


async def test_the_event_list_carries_each_events_clip(api: Api, flagged: Any) -> None:
    state = (await api.client.get(f"/api/exams/{flagged['exam']}", headers=ian(api))).json()
    [event] = state["events"]
    assert event["clip"]["status"] == "ready"
    assert event["clip"]["can_watch"] is True
    assert event["clip"]["marker_seconds"] == 2.0


async def test_the_policy_comes_from_settings_not_from_code(
    fake_sis: FakeSIS, tmp_path: Path
) -> None:
    settings = make_settings(
        clip_storage_dir=tmp_path,
        clip_scope="full",
        clip_pre_roll_seconds=4,
        clip_post_roll_seconds=6,
        clip_max_seconds=30,
        clip_retention_dismissed_days=3,
        clip_retention_kept_days=60,
    )
    async for api in build_api(settings, fake_sis, now=NOW):
        await api.onboard()
        body = (await api.client.get("/api/proctoring/clip-policy", headers=ian(api))).json()
    assert body == {
        "enabled": True,
        "encoder_available": True,
        "scope": "full",
        "pre_roll_seconds": 4.0,
        "post_roll_seconds": 6.0,
        "max_seconds": 30.0,
        "retention_dismissed_days": 3,
        "retention_kept_days": 60,
    }


# -- the stream: ranges, and every playback logged ------------------------------------------------


async def test_the_stream_serves_the_whole_clip_and_logs_who_played_it(
    api: Api, flagged: Any
) -> None:
    stored = api.app.state.clips.storage.size(flagged["clip"].storage_key)
    response = await api.client.get(
        clip_path(flagged["exam"], flagged["event"]) + "/stream", headers=ian(api)
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["accept-ranges"] == "bytes"
    assert int(response.headers["content-length"]) == stored == len(response.content)
    assert "no-store" in response.headers["cache-control"]
    assert response.content[4:8] == b"ftyp", "an MP4, from its first box"

    [row] = await access_rows(api)
    assert (row.accessed_by, row.accessed_by_role) == ("USR-I1", Role.INSTRUCTOR)
    assert (row.byte_start, row.byte_end) == (0, stored - 1)
    assert row.accessed_at == NOW


async def test_ranges_serve_exactly_the_bytes_asked_for_so_a_player_can_seek(
    api: Api, flagged: Any
) -> None:
    stream = clip_path(flagged["exam"], flagged["event"]) + "/stream"
    whole = (await api.client.get(stream, headers=ian(api))).content
    size = len(whole)

    first = await api.client.get(stream, headers={**ian(api), "Range": "bytes=0-99"})
    assert first.status_code == 206
    assert first.headers["content-range"] == f"bytes 0-99/{size}"
    assert first.content == whole[:100]

    rest = await api.client.get(stream, headers={**ian(api), "Range": "bytes=100-"})
    assert rest.status_code == 206
    assert rest.headers["content-range"] == f"bytes 100-{size - 1}/{size}"
    assert first.content + rest.content == whole

    tail = await api.client.get(stream, headers={**ian(api), "Range": "bytes=-50"})
    assert tail.status_code == 206
    assert tail.content == whole[-50:]

    logged = [(row.byte_start, row.byte_end) for row in await access_rows(api)]
    assert sorted(logged) == sorted(
        [(0, size - 1), (0, 99), (100, size - 1), (size - 50, size - 1)]
    ), "every request that served bytes is in the log, with the bytes it served"


async def test_a_range_past_the_end_is_416_and_serves_nothing(api: Api, flagged: Any) -> None:
    stream = clip_path(flagged["exam"], flagged["event"]) + "/stream"
    size = api.app.state.clips.storage.size(flagged["clip"].storage_key)
    response = await api.client.get(stream, headers={**ian(api), "Range": f"bytes={size}-"})
    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{size}"
    assert await access_rows(api) == [], "nothing was played, so nothing is logged"


async def test_the_ui_may_send_range_and_read_content_range_across_origins(api: Api) -> None:
    preflight = await api.client.options(
        "/api/exams/x/events/y/clip/stream",
        headers={
            "Origin": "http://localhost:5174",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,range",
        },
    )
    assert preflight.status_code == 200
    simple = await api.client.get("/api/health", headers={"Origin": "http://localhost:5174"})
    exposed = simple.headers["access-control-expose-headers"].casefold()
    assert "content-range" in exposed
    assert "content-disposition" in exposed


# -- who may watch ---------------------------------------------------------------------------------


async def test_a_student_gets_no_access_to_proctoring_evidence(api: Api, flagged: Any) -> None:
    path = clip_path(flagged["exam"], flagged["event"])
    for method, url in (
        ("GET", path),
        ("GET", path + "/stream"),
        ("GET", "/api/proctoring/clip-policy"),
        ("POST", f"/api/exams/{flagged['exam']}/flags"),
    ):
        response = await api.client.request(method, url, headers=a_student(api), json={})
        assert response.status_code == 403, (url, response.text)
    assert await access_rows(api) == []


async def test_an_instructor_outside_the_exam_cannot_see_its_clip(api: Api, flagged: Any) -> None:
    path = clip_path(flagged["exam"], flagged["event"])
    for url in (path, path + "/stream"):
        response = await api.client.get(url, headers=ina(api))
        assert response.status_code == 404, response.text
    assert await access_rows(api) == []


async def test_in_a_shared_hall_only_the_students_own_instructor_and_directors_watch(
    shared_hall: Api, tmp_path: Path
) -> None:
    api = shared_hall
    exam_id = await start_exam(api, "S1", "S3", headers=director(api))
    ians_student = await an_event(api, exam_id, await student(api, "S001"))
    inas_student = await an_event(api, exam_id, await student(api, "S004"))
    nobodys = await an_event(api, exam_id, None)
    for event_id in (ians_student, inas_student, nobodys):
        await a_ready_clip(api, exam_id, event_id, tmp_path)

    def watch(event_id: uuid.UUID, headers: dict[str, str]) -> Any:
        return api.client.get(clip_path(exam_id, event_id) + "/stream", headers=headers)

    assert (await watch(ians_student, ian(api))).status_code == 200
    refused = await watch(inas_student, ian(api))
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "clip_not_yours"
    assert (await watch(inas_student, ina(api))).status_code == 200
    assert (await watch(ians_student, ina(api))).status_code == 403
    # Nobody's seat: a whole-room picture, for any instructor of the exam.
    assert (await watch(nobodys, ian(api))).status_code == 200
    assert (await watch(nobodys, ina(api))).status_code == 200
    for event_id in (ians_student, inas_student, nobodys):
        assert (await watch(event_id, director(api))).status_code == 200

    # Ian invigilates the hall, so he sees that every flag exists; only the video is withheld.
    events = (await api.client.get(f"/api/exams/{exam_id}/events", headers=ian(api))).json()
    can_watch = {event["id"]: event["clip"]["can_watch"] for event in events}
    assert can_watch == {str(ians_student): True, str(inas_student): False, str(nobodys): True}


async def test_another_universitys_clip_is_not_found(api: Api, tmp_path: Path) -> None:
    async with api.app.state.db.sessionmaker() as session:
        elsewhere = University(sis_university_id="U2", name="Elsewhere", timezone="UTC")
        session.add(elsewhere)
        await session.flush()
        exam = ExamSession(
            university_id=elsewhere.id,
            course_section_ids=[uuid.uuid4()],
            created_by="USR-U2",
            start_time=NOW,
            scheduled_end=NOW + timedelta(hours=2),
        )
        session.add(exam)
        await session.commit()
        exam_id = exam.id
    event_id = await an_event(api, exam_id, None)
    await a_ready_clip(api, exam_id, event_id, tmp_path)

    for headers in (director(api), ian(api)):
        for url in (clip_path(exam_id, event_id), clip_path(exam_id, event_id) + "/stream"):
            assert (await api.client.get(url, headers=headers)).status_code == 404
    assert await access_rows(api) == []


async def test_a_flag_with_no_clip_says_so(api: Api) -> None:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    event_id = await an_event(api, exam_id, await student(api, "S001"))
    response = await api.client.get(clip_path(exam_id, event_id), headers=ian(api))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "clip_not_found"
    state = (await api.client.get(f"/api/exams/{exam_id}", headers=ian(api))).json()
    assert state["events"][0]["clip"] is None


# -- retention -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("decision", "kept_for"), [("dismissed", timedelta(days=7)), ("confirmed", timedelta(days=90))]
)
async def test_the_review_decides_how_long_the_evidence_is_kept(
    api: Api, flagged: Any, decision: str, kept_for: timedelta
) -> None:
    reviewed = await api.client.patch(
        f"/api/exams/{flagged['exam']}/events/{flagged['event']}",
        json={"review_status": decision},
        headers=ian(api),
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["clip"]["purge_after"] == (NOW + kept_for).isoformat().replace(
        "+00:00", "Z"
    )
    async with api.app.state.db.sessionmaker() as session:
        clip = await session.get(ProctoringClip, flagged["clip"].id)
    assert clip is not None
    assert clip.purge_after == NOW + kept_for


async def test_the_purge_deletes_evidence_whose_time_is_up_and_says_so(
    api: Api, flagged: Any
) -> None:
    storage = api.app.state.clips.storage
    key = flagged["clip"].storage_key
    due = flagged["clip"].purge_after

    async with api.app.state.db.sessionmaker() as session:
        early = await clip_service.purge_due(session, storage, now=due - timedelta(seconds=1))
        await session.commit()
    assert early.clips == 0
    assert storage.size(key) > 0, "one second early, nothing is touched"

    async with api.app.state.db.sessionmaker() as session:
        result = await clip_service.purge_due(session, storage, now=due)
        await session.commit()
    assert (result.clips, result.files, result.deferred) == (1, 1, 0)
    assert not (storage.root / key).exists(), "the video is gone from disk"

    async with api.app.state.db.sessionmaker() as session:
        clip = await session.get(ProctoringClip, flagged["clip"].id)
    assert clip is not None
    assert clip.status is ClipStatus.EXPIRED
    assert clip.storage_key is None
    assert clip.purged_at == due

    path = clip_path(flagged["exam"], flagged["event"])
    assert (await api.client.get(path, headers=ian(api))).json()["status"] == "expired"
    gone = await api.client.get(path + "/stream", headers=ian(api))
    assert gone.status_code == 410
    assert gone.json()["error"]["code"] == "clip_expired"


async def test_a_shared_recording_is_deleted_only_when_no_event_still_needs_it(
    api: Api, flagged: Any, tmp_path: Path
) -> None:
    storage = api.app.state.clips.storage
    key = flagged["clip"].storage_key
    later_event = await an_event(api, flagged["exam"], flagged["student"])
    # Two events, one file: the first is due in 7 days (dismissed), the second in 90.
    async with api.app.state.db.sessionmaker() as session:
        first = await session.get(ProctoringClip, flagged["clip"].id)
        assert first is not None
        first.purge_after = NOW + timedelta(days=7)
        await session.commit()
    await a_ready_clip(
        api, flagged["exam"], later_event, tmp_path, key=key, purge_after=NOW + timedelta(days=90)
    )

    async with api.app.state.db.sessionmaker() as session:
        result = await clip_service.purge_due(session, storage, now=NOW + timedelta(days=8))
        await session.commit()
    assert (result.clips, result.files) == (1, 0), (
        "the dismissed flag's access ends; the file stays"
    )
    assert (storage.root / key).exists()

    async with api.app.state.db.sessionmaker() as session:
        result = await clip_service.purge_due(session, storage, now=NOW + timedelta(days=91))
        await session.commit()
    assert (result.clips, result.files) == (1, 1)
    assert not (storage.root / key).exists()


async def test_a_file_that_cannot_be_deleted_is_retried_never_marked_gone(
    api: Api, flagged: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    storage = api.app.state.clips.storage

    def locked(_key: str) -> None:
        raise PermissionError("the file is open")  # e.g. being streamed, on Windows

    monkeypatch.setattr(storage, "delete", locked)
    async with api.app.state.db.sessionmaker() as session:
        result = await clip_service.purge_due(
            session, storage, now=flagged["clip"].purge_after + timedelta(days=1)
        )
        await session.commit()
    assert (result.clips, result.deferred) == (0, 1)
    async with api.app.state.db.sessionmaker() as session:
        clip = await session.get(ProctoringClip, flagged["clip"].id)
    assert clip is not None
    assert clip.status is ClipStatus.READY, "still there, so still ready"


async def test_the_scheduled_purge_runs_on_the_injected_clock(api: Api, flagged: Any) -> None:
    storage = api.app.state.clips.storage
    frozen = flagged["clip"].purge_after + timedelta(hours=1)
    stop = asyncio.Event()
    task = asyncio.create_task(
        run_purge(
            api.app.state.db.sessionmaker,
            storage,
            clock=lambda: frozen,
            interval_seconds=3600,
            stop=stop,
        )
    )
    try:
        for _ in range(100):
            async with api.app.state.db.sessionmaker() as session:
                clip = await session.get(ProctoringClip, flagged["clip"].id)
            if clip is not None and clip.status is ClipStatus.EXPIRED:
                break
            await asyncio.sleep(0.05)
    finally:
        stop.set()
        await asyncio.wait_for(task, timeout=5)
    assert clip is not None
    assert clip.status is ClipStatus.EXPIRED
    assert clip.purged_at == frozen


async def test_clips_left_processing_by_a_restart_are_marked_failed(api: Api) -> None:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    event_id = await an_event(api, exam_id, await student(api, "S001"))
    async with api.app.state.db.sessionmaker() as session:
        session.add(
            ProctoringClip(
                event_id=event_id,
                exam_session_id=exam_id,
                recording_id=uuid.uuid4(),
                camera_id=CAMERA,
                scope=ClipScope.ZONE,
                status=ClipStatus.PROCESSING,
                purge_after=NOW + timedelta(days=90),
            )
        )
        await session.commit()
    async with api.app.state.db.sessionmaker() as session:
        assert await clip_service.fail_abandoned(session) == 1
        await session.commit()
    body = (await api.client.get(clip_path(exam_id, event_id), headers=ian(api))).json()
    assert body["status"] == "failed"
    assert "restarted" in body["failure_reason"]


# -- "Flag incident" -------------------------------------------------------------------------------


def stream_frames(
    api: Api, exam_id: uuid.UUID, seconds: range | list[float], camera: str = CAMERA
) -> None:
    """What the camera socket does with each frame: into that camera's buffer, stamped."""
    for second in seconds:
        api.app.state.clips.recorder.frame(
            exam_id,
            camera,
            room_jpeg("alice", shade=int(second * 4)),
            NOW + timedelta(seconds=second),
        )


async def place_in_seat(api: Api, exam_id: uuid.UUID, student_id: uuid.UUID) -> None:
    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
    assert exam is not None
    live = api.app.state.live_exams.open(
        exam_id=exam.id,
        university_id=exam.university_id,
        section_ids=frozenset(exam.course_section_ids),
        sections_by_student={},
        names={},
        recognised=set(),
        durations=Durations(),
    )
    live.view(CAMERA).seats.anchor(student_id, SEAT, now=NOW)


async def test_flagging_a_camera_that_is_not_streaming_is_refused(api: Api) -> None:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    response = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"camera_id": CAMERA}, headers=ian(api)
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "camera_not_streaming"


async def test_flagging_a_camera_makes_an_instructor_flag_with_a_clip_of_the_moment(
    api: Api,
) -> None:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    stream_frames(api, exam_id, [s / 2 for s in range(0, 20)])  # 0 .. 9.5 s
    pressed = await api.client.post(
        f"/api/exams/{exam_id}/flags",
        json={"camera_id": CAMERA, "note": "someone at the door"},
        headers=ian(api),
    )
    assert pressed.status_code == 201, pressed.text
    event = pressed.json()
    assert event["event_type"] == "instructor_flag"
    assert event["confidence"] is None, "a person's judgement has no model confidence"
    assert event["flagged_by"] == "USR-I1"
    assert event["review_status"] == "unreviewed", "still a flag for review, like any other"
    assert event["timestamp"] == (NOW + timedelta(seconds=9.5)).isoformat().replace("+00:00", "Z")
    assert event["details"]["note"] == "someone at the door"
    assert event["clip"]["status"] == "processing"

    stream_frames(api, exam_id, [s / 2 for s in range(20, 31)])  # through 15 s: past press + 5
    await api.app.state.clips.worker.drain()

    clip = (
        await api.client.get(clip_path(exam_id, uuid.UUID(event["id"])), headers=ian(api))
    ).json()
    assert clip["status"] == "ready", clip
    assert clip["scope"] == "full", "a whole-camera flag keeps the whole frame"
    assert clip["duration_seconds"] == pytest.approx(10.0), "5 s before the press, 5 s after"
    assert clip["marker_seconds"] == pytest.approx(5.0), "the marker is the press"
    video = await api.client.get(clip["stream_path"], headers=ian(api))
    assert video.status_code == 200
    assert video.content[4:8] == b"ftyp"


async def test_flagging_a_seat_crops_to_it(api: Api) -> None:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    sara = await student(api, "S001")
    stream_frames(api, exam_id, [s / 2 for s in range(0, 20)])

    no_seat = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"student_id": str(sara)}, headers=ian(api)
    )
    assert no_seat.status_code == 409
    assert no_seat.json()["error"]["code"] == "no_seat_zone"

    await place_in_seat(api, exam_id, sara)
    state = (await api.client.get(f"/api/exams/{exam_id}", headers=ian(api))).json()
    assert state["seated_student_ids"] == [str(sara)]
    assert state["camera_feeds"] == [{"camera_id": CAMERA, "label": "Exam page camera"}]

    pressed = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"student_id": str(sara)}, headers=ian(api)
    )
    assert pressed.status_code == 201, pressed.text
    assert pressed.json()["student_id"] == str(sara)
    assert pressed.json()["camera_id"] == CAMERA, "the camera that placed her"
    stream_frames(api, exam_id, [s / 2 for s in range(20, 31)])
    await api.app.state.clips.worker.drain()
    clip = (
        await api.client.get(clip_path(exam_id, uuid.UUID(pressed.json()["id"])), headers=ian(api))
    ).json()
    assert clip["status"] == "ready"
    assert clip["scope"] == "zone"


async def test_a_student_not_sitting_the_exam_cannot_be_flagged(api: Api) -> None:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    stream_frames(api, exam_id, [0.0, 0.5])
    outsider = await student(api, "S003")  # section S2, not in this exam
    response = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"student_id": str(outsider)}, headers=ian(api)
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "student_not_in_exam"


async def test_an_ended_exam_cannot_be_flagged(api: Api) -> None:
    exam_id = await start_exam(api, "S1", headers=ian(api))
    stream_frames(api, exam_id, [0.0, 0.5])
    await api.client.post(f"/api/exams/{exam_id}/end", headers=ian(api))
    response = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"camera_id": CAMERA}, headers=ian(api)
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "exam_ended"


# -- when encoding fails ---------------------------------------------------------------------------


class BrokenEncoder:
    def encode(self, *_args: object, **_kwargs: object) -> Any:
        raise ClipEncodingError("ffmpeg could not encode the clip: Invalid data found")


async def test_an_encoder_failure_leaves_the_event_intact_with_the_clip_failed(api: Api) -> None:
    api.app.state.clips.worker.encoder = BrokenEncoder()
    exam_id = await start_exam(api, "S1", headers=ian(api))
    stream_frames(api, exam_id, [s / 2 for s in range(0, 20)])
    pressed = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"camera_id": CAMERA}, headers=ian(api)
    )
    event_id = uuid.UUID(pressed.json()["id"])
    stream_frames(api, exam_id, [s / 2 for s in range(20, 31)])
    await api.app.state.clips.worker.drain()

    [event] = (await api.client.get(f"/api/exams/{exam_id}/events", headers=ian(api))).json()
    assert event["id"] == str(event_id), "the flag itself is untouched"
    assert event["review_status"] == "unreviewed"
    assert event["clip"]["status"] == "failed"
    assert event["clip"]["failure_reason"] == "ffmpeg could not encode the clip: Invalid data found"

    stream = await api.client.get(clip_path(exam_id, event_id) + "/stream", headers=ian(api))
    assert stream.status_code == 409
    assert stream.json()["error"]["code"] == "clip_failed"
    # And it can still be reviewed: evidence failing never blocks the human decision.
    reviewed = await api.client.patch(
        f"/api/exams/{exam_id}/events/{event_id}",
        json={"review_status": "dismissed"},
        headers=ian(api),
    )
    assert reviewed.status_code == 200


async def test_no_ffmpeg_means_every_clip_fails_with_the_reason(api: Api) -> None:
    worker = api.app.state.clips.worker
    worker.encoder = None
    worker.encoder_problem = "ffmpeg is not available, so evidence clips cannot be made."
    exam_id = await start_exam(api, "S1", headers=ian(api))
    stream_frames(api, exam_id, [s / 2 for s in range(0, 20)])
    pressed = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"camera_id": CAMERA}, headers=ian(api)
    )
    stream_frames(api, exam_id, [s / 2 for s in range(20, 31)])
    await worker.drain()
    clip = (
        await api.client.get(clip_path(exam_id, uuid.UUID(pressed.json()["id"])), headers=ian(api))
    ).json()
    assert clip["status"] == "failed"
    assert clip["failure_reason"].startswith("ffmpeg is not available")


# -- never pushed ----------------------------------------------------------------------------------


async def test_evidence_is_never_pushed(api: Api) -> None:
    """Record, encode, watch, review and purge: not one email or WhatsApp is even queued."""
    exam_id = await start_exam(api, "S1", headers=ian(api))
    stream_frames(api, exam_id, [s / 2 for s in range(0, 20)])
    pressed = await api.client.post(
        f"/api/exams/{exam_id}/flags", json={"camera_id": CAMERA}, headers=ian(api)
    )
    stream_frames(api, exam_id, [s / 2 for s in range(20, 31)])
    await api.app.state.clips.worker.drain()
    event_id = uuid.UUID(pressed.json()["id"])
    await api.client.get(clip_path(exam_id, event_id) + "/stream", headers=ian(api))
    await api.client.patch(
        f"/api/exams/{exam_id}/events/{event_id}",
        json={"review_status": "dismissed"},
        headers=ian(api),
    )
    async with api.app.state.db.sessionmaker() as session:
        await clip_service.purge_due(
            session, api.app.state.clips.storage, now=NOW + timedelta(days=30)
        )
        await session.commit()
        queued = await session.scalar(select(func.count()).select_from(NotificationLog))
    assert queued == 0
    # And no message the platform can send even mentions a clip.
    assert "clip" not in inspect.getsource(templates).casefold()
