"""Live attendance: start, mark, review, override, finalize (spec §4.4, plan §9.2, D3).

Real `mrsad_test` database throughout. The model is the stub from `fake_inference.py`, so the
frames are deterministic and the awkward cases (a lookalike, a stranger, a student who dropped
mid-session) can actually be produced.

The property most of these defend: **an absence does not exist until an instructor finalizes.**
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import AttendanceSessionStatus, AttendanceStatus, StudentStatus
from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.attendance_service import records_for, session_roster
from app.features.attendance.services.live_session_registry import LiveSessionRegistry
from app.models import Attendance, AttendanceSession, ManualOverrideLog, Student
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import STUB_MODEL_VERSION, StubInferencePool, vector_for
from tests.fake_sis import FakeSIS

# The fake SIS timetable puts CSIS222 sections A and B together on Monday 08:00-09:30, Beirut.
DURING_CLASS = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)


@pytest.fixture
async def taking(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    # Frozen mid-class, so the detected session is deterministic whatever day the suite runs.
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def current_key(api: Api, *, token: str | None = None) -> str:
    response = await api.client.get(
        "/api/attendance/current", headers=bearer(token or api.sis.instructor_token("I1"))
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["session"] is not None, "the fake SIS timetable should have a session now"
    return str(body["session"]["key"])


async def start(api: Api, *, token: str | None = None) -> dict:
    key = await current_key(api, token=token)
    response = await api.client.post(
        "/api/attendance/sessions",
        json={"session_key": key},
        headers=bearer(token or api.sis.instructor_token("I1")),
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


async def student_ids(api: Api) -> dict[str, uuid.UUID]:
    async with api.app.state.db.sessionmaker() as session:
        rows = await session.scalars(select(Student))
        return {student.student_number: student.id for student in rows}


async def enroll_face(api: Api, student_id: uuid.UUID, identity: str) -> None:
    """Give a student stored embeddings so the camera can recognise them."""
    from app.models import FaceEmbedding

    async with api.app.state.db.sessionmaker() as session:
        session.add_all(
            FaceEmbedding(
                student_id=student_id,
                embedding=vector_for(identity, variant=n),
                model_version=STUB_MODEL_VERSION,
            )
            for n in range(3)
        )
        await session.commit()


async def send_frames(
    api: Api, session_id: uuid.UUID, identity: str, *, count: int, start_at: datetime
) -> list[live_attendance.FrameResult]:
    """Drive the frame pipeline directly, as the camera socket does, with a frozen clock."""
    registry: LiveSessionRegistry = api.app.state.live_sessions
    live = registry.get(session_id)
    assert live is not None, "the live session should be open"
    results = []
    async with api.app.state.db.sessionmaker() as session:
        attendance = await session.get(AttendanceSession, session_id)
        assert attendance is not None
        for index in range(count):
            results.append(
                await live_attendance.process_frame(
                    session,
                    attendance=attendance,
                    live=live,
                    embeddings=[tuple(vector_for(identity, variant=100 + index))],
                    settings=api.settings,
                    model_version=STUB_MODEL_VERSION,
                    hub=api.app.state.event_hub,
                    now=start_at + timedelta(seconds=index),
                )
            )
    return results


async def open_live(api: Api, session_id: uuid.UUID) -> None:
    """Open the in-memory session the camera socket would have opened."""
    registry: LiveSessionRegistry = api.app.state.live_sessions
    async with api.app.state.db.sessionmaker() as session:
        attendance = await session.get(AttendanceSession, session_id)
        assert attendance is not None
        roster = await session_roster(session, attendance)
        records = await records_for(session, attendance)
        registry.open(
            session_id=attendance.id,
            university_id=attendance.university_id,
            section_ids=frozenset(attendance.section_ids),
            sections_by_student={e.student_id: e.section_id for e in roster},
            names={e.student_id: e.name for e in roster},
            already_present={r.student_id for r in records},
            thresholds=live_attendance.thresholds_from(api.settings),
            confirm_k=api.settings.confirm_k,
            window_seconds=api.settings.confirm_window_seconds,
        )


# -- starting ---------------------------------------------------------------------------------


async def test_starting_uses_the_detected_session_not_a_chosen_course(taking: Api) -> None:
    body = await start(taking)
    assert body["session"]["status"] == "active"
    assert body["session"]["course"]["course_code"] == "CSIS222"
    # A combined session: both sections of the same course at the same time (spec §4.4).
    assert len(body["session"]["sections"]) == 2
    assert body["session"]["accepting_frames"] is True
    # Nobody is absent yet — before Finalize, "absent" does not exist.
    assert body["records"] == []
    assert len(body["not_yet_seen"]) == body["session"]["roster_count"]


async def test_starting_twice_returns_the_same_session(taking: Api) -> None:
    """A page reload must not split one class into two sessions."""
    first = await start(taking)
    second = await start(taking)
    assert first["session"]["id"] == second["session"]["id"]

    async with taking.app.state.db.sessionmaker() as session:
        count = len((await session.scalars(select(AttendanceSession))).all())
    assert count == 1


async def test_a_session_that_is_not_happening_now_cannot_be_started(taking: Api) -> None:
    response = await taking.client.post(
        "/api/attendance/sessions",
        json={"session_key": "schedule:made-up:2026-09-21:0800-0930"},
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "session_not_current"


async def test_a_student_cannot_start_a_session(taking: Api) -> None:
    response = await taking.client.post(
        "/api/attendance/sessions",
        json={"session_key": "anything"},
        headers=bearer(taking.sis.student_token()),
    )
    assert response.status_code == 403


async def test_another_instructors_session_is_not_found(taking: Api) -> None:
    body = await start(taking)
    response = await taking.client.get(
        f"/api/attendance/sessions/{body['session']['id']}",
        headers=bearer(taking.sis.instructor_token("I2")),
    )
    assert response.status_code == 404


async def test_a_director_can_see_any_session_in_their_university(taking: Api) -> None:
    body = await start(taking)
    response = await taking.client.get(
        f"/api/attendance/sessions/{body['session']['id']}",
        headers=bearer(taking.sis.director_token()),
    )
    assert response.status_code == 200


# -- recognition ------------------------------------------------------------------------------


async def test_three_confirmations_mark_a_student_present(taking: Api) -> None:
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)

    results = await send_frames(taking, session_id, "alice", count=3, start_at=DURING_CLASS)
    assert [len(r.marked) for r in results] == [0, 0, 1]

    state = await taking.client.get(
        f"/api/attendance/sessions/{session_id}", headers=bearer(taking.sis.instructor_token("I1"))
    )
    records = state.json()["records"]
    assert len(records) == 1
    assert records[0]["status"] == "present"
    assert records[0]["marked_by"] == "ai"
    assert records[0]["review_status"] == "unreviewed"
    assert records[0]["confidence"] is not None


async def test_one_frame_marks_nobody(taking: Api) -> None:
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)

    await send_frames(taking, session_id, "alice", count=1, start_at=DURING_CLASS)
    async with taking.app.state.db.sessionmaker() as session:
        assert (await session.scalars(select(Attendance))).all() == []


async def test_a_stranger_is_never_marked(taking: Api) -> None:
    """Someone walking past the camera who is not on this roster."""
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)

    results = await send_frames(taking, session_id, "a-stranger", count=5, start_at=DURING_CLASS)
    assert all(result.marked == [] for result in results)
    assert all(result.unmatched == 1 for result in results)


async def test_a_student_not_on_this_roster_is_never_marked(taking: Api) -> None:
    """The roster filter (plan §9.2 step 3).

    Someone enrolled at the same university but not in this class — a friend sitting in, or a
    student from the next lecture — must not be marked present here, however well the model
    recognises them.
    """
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])

    async with taking.app.state.db.sessionmaker() as session:
        university_id = (await session.scalar(select(AttendanceSession))).university_id
        outsider = Student(
            university_id=university_id,
            sis_student_id="ST-OUT",
            sis_user_id="USR-ST-OUT",
            name="Not In This Class",
            student_number="S999",
            email="out@u1.example",
            phone=None,
            status=StudentStatus.ACTIVE,
            synced_at=DURING_CLASS,
        )
        session.add(outsider)
        await session.commit()
        outsider_id = outsider.id
    await enroll_face(taking, outsider_id, "outsider")
    await open_live(taking, session_id)

    results = await send_frames(taking, session_id, "outsider", count=5, start_at=DURING_CLASS)
    assert all(result.marked == [] for result in results)
    # `unmatched` is what proves the roster filter did the work: the face must not even be a
    # candidate. Without the filter it would be the top match on every frame, and a stranger's
    # score would start competing with the real students' for the runner-up margin.
    assert all(result.unmatched == 1 for result in results)
    assert all(result.suggested == [] for result in results)
    async with taking.app.state.db.sessionmaker() as session:
        assert (await session.scalars(select(Attendance))).all() == []


async def test_marks_land_under_the_students_own_section(taking: Api) -> None:
    """A combined session covers two sections; each row is recorded under the right one."""
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S004"], "dana")  # ST4 is in section B
    await open_live(taking, session_id)
    await send_frames(taking, session_id, "dana", count=3, start_at=DURING_CLASS)

    async with taking.app.state.db.sessionmaker() as session:
        record = await session.scalar(select(Attendance))
        assert record is not None
        roster_entry = next(
            entry
            for entry in await session_roster(
                session, await session.get(AttendanceSession, session_id)
            )
            if entry.student_id == students["S004"]
        )
        assert record.section_id == roster_entry.section_id


async def test_a_marked_student_is_not_marked_again(taking: Api) -> None:
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)

    await send_frames(taking, session_id, "alice", count=10, start_at=DURING_CLASS)
    async with taking.app.state.db.sessionmaker() as session:
        assert len((await session.scalars(select(Attendance))).all()) == 1


# -- review, override, finalize -----------------------------------------------------------------


async def test_an_instructor_can_mark_someone_the_camera_missed(taking: Api) -> None:
    body = await start(taking)
    session_id = body["session"]["id"]
    students = await student_ids(taking)

    response = await taking.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{students['S001']}",
        json={"status": "present", "reason": "sitting behind a pillar"},
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    record = response.json()
    assert record["status"] == "present"
    assert record["marked_by"].startswith("instructor:")
    assert record["review_status"] == "overridden"
    assert record["confidence"] is None  # a human's mark carries no model confidence


async def test_every_override_is_logged(taking: Api) -> None:
    body = await start(taking)
    session_id = body["session"]["id"]
    students = await student_ids(taking)
    await taking.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{students['S001']}",
        json={"status": "present", "reason": "sitting behind a pillar"},
        headers=bearer(taking.sis.instructor_token("I1")),
    )

    async with taking.app.state.db.sessionmaker() as session:
        log = await session.scalar(select(ManualOverrideLog))
    assert log is not None
    assert log.action_type == "attendance_override"
    assert log.performed_by == "USR-I1"
    assert log.performed_by_role == "instructor"
    assert log.reason == "sitting behind a pillar"
    assert log.details["to"] == "present"
    assert log.details["from"] is None


async def test_overriding_an_ai_mark_records_what_it_replaced(taking: Api) -> None:
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)
    await send_frames(taking, session_id, "alice", count=3, start_at=DURING_CLASS)

    response = await taking.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{students['S001']}",
        json={"status": "absent", "reason": "that was their twin"},
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "absent"

    # The model's confidence described a mark the instructor has just replaced; keeping it would
    # attach the AI's certainty to a human's decision.
    assert response.json()["confidence"] is None
    assert response.json()["marked_by"].startswith("instructor:")

    async with taking.app.state.db.sessionmaker() as session:
        record = await session.scalar(select(Attendance))
        log = await session.scalar(select(ManualOverrideLog))
    assert record is not None
    assert record.confidence is None
    assert log is not None
    assert log.details["from"]["status"] == "present"
    assert log.details["from"]["marked_by"] == "ai"
    assert log.details["from"]["confidence"] is not None  # what it replaced is still recorded
    assert log.details["to"] == "absent"


async def test_a_student_the_instructor_marked_absent_is_not_re_marked_immediately(
    taking: Api,
) -> None:
    """Overriding to absent must stick, not be undone by the next frame."""
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)
    await send_frames(taking, session_id, "alice", count=3, start_at=DURING_CLASS)
    await taking.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{students['S001']}",
        json={"status": "absent"},
        headers=bearer(taking.sis.instructor_token("I1")),
    )

    # The camera keeps seeing them; the record must not flip back on its own.
    await send_frames(
        taking, session_id, "alice", count=3, start_at=DURING_CLASS + timedelta(minutes=1)
    )
    async with taking.app.state.db.sessionmaker() as session:
        record = await session.scalar(select(Attendance))
    assert record is not None
    assert record.status is AttendanceStatus.ABSENT
    assert record.marked_by.startswith("instructor:")


async def test_confirming_keeps_the_mark_attributed_to_the_ai(taking: Api) -> None:
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)
    await send_frames(taking, session_id, "alice", count=3, start_at=DURING_CLASS)

    response = await taking.client.post(
        f"/api/attendance/sessions/{session_id}/records/{students['S001']}/confirm",
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "confirmed"
    assert body["marked_by"] == "ai"  # a human agreeing is not a human observation
    assert body["confidence"] is not None


async def test_ending_stops_the_cameras_without_deciding_anything(taking: Api) -> None:
    body = await start(taking)
    session_id = body["session"]["id"]
    response = await taking.client.post(
        f"/api/attendance/sessions/{session_id}/end",
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ended"
    assert response.json()["accepting_frames"] is False

    async with taking.app.state.db.sessionmaker() as session:
        assert (await session.scalars(select(Attendance))).all() == []  # still no absences


async def test_an_ended_session_waits_to_be_finalized(taking: Api) -> None:
    body = await start(taking)
    session_id = body["session"]["id"]
    await taking.client.post(
        f"/api/attendance/sessions/{session_id}/end",
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    response = await taking.client.get(
        "/api/attendance/pending-finalization",
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert [item["id"] for item in response.json()] == [session_id]


async def test_finalize_writes_the_absences(taking: Api) -> None:
    """The moment an absence starts to exist (D3)."""
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    roster_count = body["session"]["roster_count"]
    students = await student_ids(taking)
    await enroll_face(taking, students["S001"], "alice")
    await open_live(taking, session_id)
    await send_frames(taking, session_id, "alice", count=3, start_at=DURING_CLASS)

    response = await taking.client.post(
        f"/api/attendance/sessions/{session_id}/finalize",
        headers=bearer(taking.sis.instructor_token("I1")),
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["present"] == 1
    assert result["absent"] == roster_count - 1

    async with taking.app.state.db.sessionmaker() as session:
        rows = list(await session.scalars(select(Attendance)))
        attendance = await session.get(AttendanceSession, session_id)
    assert len(rows) == roster_count
    assert attendance is not None
    assert attendance.status is AttendanceSessionStatus.FINALIZED
    assert attendance.finalized_by == "USR-I1"

    absences = [row for row in rows if row.status is AttendanceStatus.ABSENT]
    # Absences are the instructor's decision, not the model's.
    assert all(row.marked_by == "instructor:USR-I1" for row in absences)
    assert all(row.confidence is None for row in absences)


async def test_finalizing_twice_is_refused(taking: Api) -> None:
    body = await start(taking)
    session_id = body["session"]["id"]
    headers = bearer(taking.sis.instructor_token("I1"))
    await taking.client.post(f"/api/attendance/sessions/{session_id}/finalize", headers=headers)
    again = await taking.client.post(
        f"/api/attendance/sessions/{session_id}/finalize", headers=headers
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "already_finalized"


async def test_a_finalized_session_is_not_overridden_here(taking: Api) -> None:
    body = await start(taking)
    session_id = body["session"]["id"]
    students = await student_ids(taking)
    headers = bearer(taking.sis.instructor_token("I1"))
    await taking.client.post(f"/api/attendance/sessions/{session_id}/finalize", headers=headers)

    response = await taking.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{students['S001']}",
        json={"status": "present"},
        headers=headers,
    )
    assert response.status_code == 409


async def test_a_student_who_dropped_is_not_on_the_roster(taking: Api) -> None:
    body = await start(taking)
    session_id = uuid.UUID(body["session"]["id"])
    before = body["session"]["roster_count"]

    taking.sis.data["rosters"]["S1"] = [
        sid for sid in taking.sis.data["rosters"]["S1"] if sid != "ST1"
    ]
    await taking.app.state.sync_service.sync(
        (await taking.client.get("/api/me", headers=bearer(taking.sis.director_token()))).json()[
            "university"
        ]["id"]
    )

    response = await taking.client.get(
        f"/api/attendance/sessions/{session_id}", headers=bearer(taking.sis.instructor_token("I1"))
    )
    assert response.json()["session"]["roster_count"] == before - 1
