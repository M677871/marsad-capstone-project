"""WebSockets (plan §7.3) and the background ticker (D-JOB-1).

The sockets run against the real ASGI app through httpx-ws-style plumbing provided by
Starlette's TestClient, because what is being checked is the protocol — who is let in, what the
first message must be, and that a token never appears in a URL.
"""

import asyncio
import contextlib
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.enums import AttendanceSessionStatus
from app.core.realtime.hub import Event, EventHub
from app.features.attendance.services import attendance_service
from app.features.attendance.services.live_session_registry import LiveSessionRegistry
from app.models import AttendanceSession, Course, CourseSection
from app.ticker import end_overdue_sessions
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool, photo, room
from tests.fake_sis import FakeSIS

DURING_CLASS = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)
AFTER_CLASS = datetime(2026, 9, 21, 7, 0, tzinfo=UTC)

UNIVERSITY = uuid.uuid4()
SECTION_A = uuid.uuid4()
SECTION_B = uuid.uuid4()


def an_event(section: uuid.UUID, university: uuid.UUID = UNIVERSITY) -> Event:
    return Event(
        type="attendance.marked",
        payload={"student_id": str(uuid.uuid4())},
        section_ids=frozenset({section}),
        university_id=university,
    )


# -- the hub ------------------------------------------------------------------------------------


async def test_a_subscriber_only_receives_events_for_sections_it_can_see() -> None:
    hub = EventHub()
    async with hub.subscribe(
        university_id=UNIVERSITY, section_ids=frozenset({SECTION_A})
    ) as subscriber:
        hub.publish(an_event(SECTION_A))
        hub.publish(an_event(SECTION_B))  # a class this instructor does not teach
        assert subscriber.queue.qsize() == 1


async def test_events_never_cross_universities() -> None:
    hub = EventHub()
    async with hub.subscribe(
        university_id=UNIVERSITY, section_ids=frozenset({SECTION_A})
    ) as subscriber:
        hub.publish(an_event(SECTION_A, university=uuid.uuid4()))
        assert subscriber.queue.empty()


async def test_a_subscriber_that_stops_reading_drops_events_rather_than_growing() -> None:
    """A slow client must not be able to grow a queue until the process dies."""
    hub = EventHub()
    async with hub.subscribe(
        university_id=UNIVERSITY, section_ids=frozenset({SECTION_A})
    ) as subscriber:
        for _ in range(500):
            hub.publish(an_event(SECTION_A))
        assert subscriber.queue.qsize() <= 100
        assert subscriber.dropped > 0


async def test_unsubscribing_stops_delivery() -> None:
    hub = EventHub()
    async with hub.subscribe(
        university_id=UNIVERSITY, section_ids=frozenset({SECTION_A})
    ) as subscriber:
        pass
    hub.publish(an_event(SECTION_A))
    assert hub.subscriber_count == 0
    assert subscriber.queue.empty()


# -- the sockets ---------------------------------------------------------------------------------


@pytest.fixture
async def taking(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    # Unpooled: TestClient runs the app in its own event loop, and asyncpg connections cannot
    # be shared between loops.
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS, pooled=False):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


@pytest.fixture
def client(taking: Api) -> Iterator[TestClient]:
    # The app's lifespan is not run (no background tasks); state is already set by create_app.
    with TestClient(taking.app) as test_client:
        yield test_client


async def started_session(api: Api) -> str:
    current = await api.client.get(
        "/api/attendance/current", headers=bearer(api.sis.instructor_token("I1"))
    )
    key = current.json()["session"]["key"]
    started = await api.client.post(
        "/api/attendance/sessions",
        json={"session_key": key},
        headers=bearer(api.sis.instructor_token("I1")),
    )
    assert started.status_code == 201, started.text
    return str(started.json()["session"]["id"])


def test_the_events_socket_authenticates_with_a_message_not_a_url(
    client: TestClient, taking: Api
) -> None:
    with client.websocket_connect("/ws/events") as socket:
        socket.send_json({"type": "auth", "token": taking.sis.instructor_token("I1")})
        ready = socket.receive_json()
    assert ready["type"] == "ready"
    assert ready["sections"] >= 1


def test_the_events_socket_refuses_a_bad_token(client: TestClient) -> None:
    with client.websocket_connect("/ws/events") as socket:
        socket.send_json({"type": "auth", "token": "not-a-token"})
        message = socket.receive_json()
    assert message["type"] == "error"
    assert message["code"] == "unauthorized"


def test_the_events_socket_refuses_anything_but_an_auth_message_first(
    client: TestClient, taking: Api
) -> None:
    with client.websocket_connect("/ws/events") as socket:
        socket.send_json({"type": "bind", "session_id": str(uuid.uuid4())})
        message = socket.receive_json()
    assert message["code"] == "bad_auth"


def test_a_student_is_refused_on_the_events_socket(client: TestClient, taking: Api) -> None:
    """Attendance events are about other people."""
    with client.websocket_connect("/ws/events") as socket:
        socket.send_json({"type": "auth", "token": taking.sis.student_token()})
        message = socket.receive_json()
    assert message["code"] == "forbidden"


def test_a_platform_admin_token_is_refused_on_the_events_socket(
    client: TestClient, taking: Api
) -> None:
    import asyncio

    token = asyncio.get_event_loop().run_until_complete(taking.admin_token())
    with client.websocket_connect("/ws/events") as socket:
        socket.send_json({"type": "auth", "token": token})
        message = socket.receive_json()
    assert message["code"] == "unauthorized"


def test_the_camera_socket_binds_to_a_session_and_reports_the_model(
    client: TestClient, taking: Api
) -> None:
    import asyncio

    session_id = asyncio.get_event_loop().run_until_complete(started_session(taking))
    with client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "auth", "token": taking.sis.instructor_token("I1")})
        socket.send_json({"type": "bind", "session_id": session_id})
        bound = socket.receive_json()
    assert bound["type"] == "bound"
    assert bound["session_id"] == session_id
    assert len(bound["model_version"]) == 64


def test_the_camera_socket_refuses_a_session_that_is_not_the_callers(
    client: TestClient, taking: Api
) -> None:
    import asyncio

    session_id = asyncio.get_event_loop().run_until_complete(started_session(taking))
    with client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "auth", "token": taking.sis.instructor_token("I2")})
        socket.send_json({"type": "bind", "session_id": session_id})
        message = socket.receive_json()
    assert message["code"] == "session_not_found"


def test_the_camera_socket_refuses_an_unknown_session(client: TestClient, taking: Api) -> None:
    with client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "auth", "token": taking.sis.instructor_token("I1")})
        socket.send_json({"type": "bind", "session_id": str(uuid.uuid4())})
        message = socket.receive_json()
    assert message["code"] == "session_not_found"


def test_a_frame_is_acknowledged_so_the_client_paces_itself(
    client: TestClient, taking: Api
) -> None:
    """Back-pressure: the page sends the next frame only after this ack."""
    import asyncio

    session_id = asyncio.get_event_loop().run_until_complete(started_session(taking))
    with client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "auth", "token": taking.sis.instructor_token("I1")})
        socket.send_json({"type": "bind", "session_id": session_id})
        socket.receive_json()
        socket.send_bytes(b"noface")
        ack = socket.receive_json()
    assert ack["type"] == "ack"
    assert ack["processed"] is True
    assert ack["faces"] == 0
    assert ack["marked"] == []


def test_an_oversized_frame_is_refused_without_closing_the_socket(
    client: TestClient, taking: Api
) -> None:
    import asyncio

    session_id = asyncio.get_event_loop().run_until_complete(started_session(taking))
    with client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "auth", "token": taking.sis.instructor_token("I1")})
        socket.send_json({"type": "bind", "session_id": session_id})
        socket.receive_json()
        socket.send_bytes(b"x" * (4 * 1024 * 1024 + 1))
        refused = socket.receive_json()
        socket.send_bytes(b"noface")
        recovered = socket.receive_json()
    assert refused["processed"] is False
    assert refused["error"] == "frame_too_large"
    assert recovered["processed"] is True


# -- a client that leaves at a bad moment ---------------------------------------------------------
#
# Found by the Phase 10 log audit: a camera page closed while its frame was still being processed
# (every "End session" click), or a socket closed before its first message, raised out of the
# handler and uvicorn logged "Exception in ASGI application" with a full traceback. These drive
# one connection straight through the ASGI app, as uvicorn does, because only there does a send
# to a departed client raise the OSError that uvicorn raises.


async def drive_socket(
    api: Api, path: str, incoming: list[dict[str, Any]], *, fail_on: str | None = None
) -> list[dict[str, Any]]:
    """Run one connection. A send whose text contains `fail_on` fails as uvicorn's would."""
    queue: list[dict[str, Any]] = [{"type": "websocket.connect"}, *incoming]
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return queue.pop(0) if queue else {"type": "websocket.disconnect", "code": 1006}

    async def send(message: dict[str, Any]) -> None:
        if fail_on and fail_on in str(message.get("text", "")):
            raise OSError("the client has gone")  # uvicorn's ClientDisconnected is an OSError
        sent.append(message)

    scope = {
        "type": "websocket",
        "asgi": {"version": "3.0"},
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "scheme": "ws",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 50000),
        "server": ("mrsad.test", 80),
        "subprotocols": [],
    }
    # Must return, not raise: an exception here is what uvicorn logs as a crash.
    await asyncio.wait_for(api.app(scope, receive, send), timeout=10)
    return sent


def text(message: dict[str, Any]) -> dict[str, Any]:
    return json.loads(message["text"])


async def test_an_events_socket_closed_before_it_authenticates_ends_quietly(taking: Api) -> None:
    sent = await drive_socket(
        taking, "/ws/events", [{"type": "websocket.disconnect", "code": 1005}]
    )
    assert [message["type"] for message in sent] == ["websocket.accept"]


async def test_an_events_socket_closed_before_it_is_told_ready_ends_quietly(taking: Api) -> None:
    auth = {"type": "auth", "token": taking.sis.instructor_token("I1")}
    await drive_socket(
        taking,
        "/ws/events",
        [{"type": "websocket.receive", "text": json.dumps(auth)}],
        fail_on="ready",
    )


async def test_a_camera_closed_before_it_authenticates_ends_quietly(taking: Api) -> None:
    await drive_socket(taking, "/ws/camera", [{"type": "websocket.disconnect", "code": 1005}])


async def test_a_camera_closed_while_its_frame_is_processed_ends_quietly(taking: Api) -> None:
    """Every "End session" click: the page closes its socket with a frame still in flight."""
    session_id = await started_session(taking)
    auth = {"type": "auth", "token": taking.sis.instructor_token("I1")}
    bind = {"type": "bind", "session_id": session_id}
    sent = await drive_socket(
        taking,
        "/ws/camera",
        [
            {"type": "websocket.receive", "text": json.dumps(auth)},
            {"type": "websocket.receive", "text": json.dumps(bind)},
            {"type": "websocket.receive", "bytes": b"noface"},
        ],
        fail_on='"ack"',
    )
    assert text(sent[-1])["type"] == "bound"  # the frame was processed; only its ack was lost
    # The camera is no longer counted against the session.
    live = taking.app.state.live_sessions.get(uuid.UUID(session_id))
    assert live is None or live.cameras == 0


# -- the ticker -----------------------------------------------------------------------------------


async def test_the_ticker_ends_a_session_whose_time_has_passed(taking: Api) -> None:
    """A class the instructor forgot to end must stop recording people walking past."""
    session_id = uuid.UUID(await started_session(taking))
    hub: EventHub = taking.app.state.event_hub
    registry: LiveSessionRegistry = taking.app.state.live_sessions

    async with taking.app.state.db.sessionmaker() as session:
        ended = await end_overdue_sessions(session, hub=hub, registry=registry, now=AFTER_CLASS)
    assert [item.id for item in ended] == [session_id]

    async with taking.app.state.db.sessionmaker() as session:
        attendance = await session.get(AttendanceSession, session_id)
    assert attendance is not None
    assert attendance.status is AttendanceSessionStatus.ENDED
    assert attendance.ended_at == AFTER_CLASS


async def test_the_ticker_leaves_a_session_that_is_still_running(taking: Api) -> None:
    session_id = uuid.UUID(await started_session(taking))
    async with taking.app.state.db.sessionmaker() as session:
        ended = await end_overdue_sessions(
            session,
            hub=taking.app.state.event_hub,
            registry=taking.app.state.live_sessions,
            now=DURING_CLASS + timedelta(minutes=5),
        )
    assert ended == []
    async with taking.app.state.db.sessionmaker() as session:
        attendance = await session.get(AttendanceSession, session_id)
    assert attendance is not None
    assert attendance.status is AttendanceSessionStatus.ACTIVE


async def test_the_ticker_never_applies_the_transition_twice(taking: Api) -> None:
    """Safe across restarts and re-entrant: the second pass finds nothing left to do."""
    await started_session(taking)
    async with taking.app.state.db.sessionmaker() as session:
        first = await end_overdue_sessions(
            session,
            hub=taking.app.state.event_hub,
            registry=taking.app.state.live_sessions,
            now=AFTER_CLASS,
        )
    async with taking.app.state.db.sessionmaker() as session:
        second = await end_overdue_sessions(
            session,
            hub=taking.app.state.event_hub,
            registry=taking.app.state.live_sessions,
            now=AFTER_CLASS + timedelta(minutes=1),
        )
    assert len(first) == 1
    assert second == []


async def test_the_ticker_never_finalizes_anything(taking: Api) -> None:
    """Absences are the instructor's to create (D3). The ticker only stops the cameras."""
    from app.models import Attendance

    session_id = uuid.UUID(await started_session(taking))
    async with taking.app.state.db.sessionmaker() as session:
        await end_overdue_sessions(
            session,
            hub=taking.app.state.event_hub,
            registry=taking.app.state.live_sessions,
            now=AFTER_CLASS,
        )
    async with taking.app.state.db.sessionmaker() as session:
        assert (await session.scalars(select(Attendance))).all() == []
        attendance = await session.get(AttendanceSession, session_id)
    assert attendance is not None
    assert attendance.finalized_at is None
    assert attendance.status is not AttendanceSessionStatus.FINALIZED


async def test_an_ended_session_is_still_listed_for_finalization(taking: Api) -> None:
    await started_session(taking)
    async with taking.app.state.db.sessionmaker() as session:
        await end_overdue_sessions(
            session,
            hub=taking.app.state.event_hub,
            registry=taking.app.state.live_sessions,
            now=AFTER_CLASS,
        )
    pending = await taking.client.get(
        "/api/attendance/pending-finalization",
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert len(pending.json()) == 1


async def test_ending_closes_the_live_session_so_frames_stop_counting(taking: Api) -> None:
    session_id = uuid.UUID(await started_session(taking))
    registry: LiveSessionRegistry = taking.app.state.live_sessions
    async with taking.app.state.db.sessionmaker() as session:
        attendance = await session.get(AttendanceSession, session_id)
        assert attendance is not None
        roster = await attendance_service.session_roster(session, attendance)
        registry.open(
            session_id=session_id,
            university_id=attendance.university_id,
            section_ids=frozenset(attendance.section_ids),
            sections_by_student={e.student_id: e.section_id for e in roster},
            names={e.student_id: e.name for e in roster},
            already_present=set(),
            thresholds=__import__(
                "app.features.attendance.services.live_attendance_service",
                fromlist=["thresholds_from"],
            ).thresholds_from(taking.settings),
            confirm_k=taking.settings.confirm_k,
            window_seconds=taking.settings.confirm_window_seconds,
        )
    assert registry.get(session_id) is not None

    async with taking.app.state.db.sessionmaker() as session:
        await end_overdue_sessions(
            session,
            hub=taking.app.state.event_hub,
            registry=registry,
            now=AFTER_CLASS,
        )
    assert registry.get(session_id) is None


# -- the exam camera socket (spec §4.5, decision D1) ---------------------------------------------


@pytest.fixture
async def invigilating(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    """An exam in progress, with one student enrolled so the camera has somebody to recognise."""
    settings = make_settings(
        proctor_multiple_persons_seconds=0.01,
        proctor_phone_seconds=0.01,
        proctor_cooldown_seconds=0.0,
    )
    async for context in build_api(settings, fake_sis, now=DURING_CLASS, pooled=False):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


@pytest.fixture
def hall(invigilating: Api) -> Iterator[TestClient]:
    with TestClient(invigilating.app) as test_client:
        yield test_client


async def _exam_with_alice(api: Api) -> tuple[str, str]:
    """Start an exam over CSIS222 and enrol its first student as "alice". Returns both ids."""
    async with api.app.state.db.sessionmaker() as session:
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        section_ids = list(
            await session.scalars(
                select(CourseSection.id).where(CourseSection.course_id == course.id)
            )
        )
    started = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(s) for s in section_ids],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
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
def exam_camera(client: TestClient, api: Api, exam_id: str) -> Iterator[tuple[Any, dict]]:
    """A camera bound to one exam, closed again however the test ends."""
    with client.websocket_connect("/ws/camera") as socket:
        socket.send_json({"type": "auth", "token": api.sis.instructor_token("I1")})
        socket.send_json({"type": "bind", "session_id": exam_id, "session_kind": "exam"})
        yield socket, socket.receive_json()


def test_the_camera_socket_binds_to_an_exam(hall: TestClient, invigilating: Api) -> None:
    import asyncio

    exam_id, _ = asyncio.get_event_loop().run_until_complete(_exam_with_alice(invigilating))
    with exam_camera(hall, invigilating, exam_id) as (_socket, bound):
        assert bound["type"] == "bound"
        assert bound["kind"] == "exam"
        assert bound["session_id"] == exam_id


def test_pre_attendance_recognises_an_enrolled_student(hall: TestClient, invigilating: Api) -> None:
    """Spec §4.5: the camera puts people on the register before monitoring begins."""
    import asyncio

    exam_id, student = asyncio.get_event_loop().run_until_complete(_exam_with_alice(invigilating))
    with exam_camera(hall, invigilating, exam_id) as (socket, _bound):
        socket.send_bytes(room("alice"))
        ack = socket.receive_json()
    assert ack["processed"] is True
    assert ack["arrived"] == [student]


def test_monitoring_does_not_embed_faces(hall: TestClient, invigilating: Api) -> None:
    """The register is settled, so the checks need to know a face is *there*, not whose it is.

    Embedding every face in every frame of a full hall is the expensive half of the pipeline —
    measured at roughly half the throughput in docs/proctoring_throughput.json. Doing it during
    monitoring would cost that for an answer nothing reads.
    """
    import asyncio

    loop = asyncio.get_event_loop()
    exam_id, _ = loop.run_until_complete(_exam_with_alice(invigilating))
    pool = invigilating.app.state.inference_pool

    with exam_camera(hall, invigilating, exam_id) as (socket, _bound):
        socket.send_bytes(room("alice"))
        socket.receive_json()
    assert pool.scenes[-1][1] is True, "pre-attendance has to embed: it is identifying people"

    closed = loop.run_until_complete(
        invigilating.client.post(
            f"/api/exams/{exam_id}/close-grace",
            headers=bearer(invigilating.sis.instructor_token("I1")),
        )
    )
    assert closed.status_code == 200, closed.text

    with exam_camera(hall, invigilating, exam_id) as (socket, _bound):
        socket.send_bytes(room("alice"))
        socket.receive_json()
    assert pool.scenes[-1][1] is False, "monitoring must not embed"


def test_a_second_person_in_a_seat_becomes_an_event_for_review(
    hall: TestClient, invigilating: Api
) -> None:
    """The whole point of D1: the event is tied to a seat, and so to a student."""
    import asyncio

    loop = asyncio.get_event_loop()
    exam_id, student = loop.run_until_complete(_exam_with_alice(invigilating))
    headers = bearer(invigilating.sis.instructor_token("I1"))

    # Pre-attendance anchors alice's seat; only then does a zone exist to watch.
    with exam_camera(hall, invigilating, exam_id) as (socket, _bound):
        socket.send_bytes(room("alice"))
        socket.receive_json()
    loop.run_until_complete(
        invigilating.client.post(f"/api/exams/{exam_id}/close-grace", headers=headers)
    )

    with exam_camera(hall, invigilating, exam_id) as (socket, _bound):
        for _ in range(4):
            socket.send_bytes(room("alice", extra_person=True))
            socket.receive_json()

    events = loop.run_until_complete(
        invigilating.client.get(f"/api/exams/{exam_id}/events", headers=headers)
    ).json()
    assert events, "somebody leaning into a seat is what this check is for"
    assert events[0]["event_type"] == "multiple_persons"
    assert events[0]["student_id"] == student, "tied to the seat's student, not the room"
    assert events[0]["review_status"] == "unreviewed", "never a verdict on its own"
