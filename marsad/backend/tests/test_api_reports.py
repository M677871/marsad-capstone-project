"""The four reports of spec §4.7, over HTTP.

Nothing here inserts an attendance or exam row by hand. Every number these tests check is
produced by driving the **real** Phase 6, 7 and 8 endpoints — start a session, override a
record, Finalize; start an exam, recognise somebody, let the grace window close. A report that
agreed with a fixture but disagreed with the platform would be worse than no report, so the
fixture is the platform.

The property most of these defend: **a report is a view of records, not a second opinion about
them.** In particular the semester summary's count has to be the same number §4.6 acted on when
it decided whether to send a warning letter.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import ProctoringEventType, ProctoringReviewStatus
from app.features.absence_automation import state_machine as absence_automation
from app.features.proctoring import service as exam_service
from app.models import (
    Course,
    CourseSection,
    ExamSession,
    ProctoringEvent,
    Semester,
    Student,
)
from app.ticker import close_due_grace_windows
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool
from tests.fake_sis import FakeSIS

# Mid-class on a day the fake SIS timetable has a CSIS222 session, so the detected session is
# deterministic whatever day the suite runs.
DURING_CLASS = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)
CLASS_DAY = date(2026, 9, 21)


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


def instructor(api: Api) -> dict[str, str]:
    return bearer(api.sis.instructor_token("I1"))


def director(api: Api) -> dict[str, str]:
    return bearer(api.sis.director_token())


async def ids(api: Api) -> dict[str, uuid.UUID]:
    async with api.app.state.db.sessionmaker() as session:
        students = await session.scalars(select(Student))
        course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
        semester = await session.scalar(select(Semester))
        found = {s.student_number: s.id for s in students}
        found["course"] = course.id
        found["semester"] = semester.id
        return found


async def run_a_class(api: Api, *, present: list[str]) -> str:
    """A real session: start it, mark `present` present, Finalize. Everyone else is absent."""
    current = await api.client.get("/api/attendance/current", headers=instructor(api))
    key = current.json()["session"]["key"]
    started = await api.client.post(
        "/api/attendance/sessions", json={"session_key": key}, headers=instructor(api)
    )
    assert started.status_code == 201, started.text
    session_id = started.json()["session"]["id"]

    known = await ids(api)
    for number in present:
        marked = await api.client.patch(
            f"/api/attendance/sessions/{session_id}/records/{known[number]}",
            json={"status": "present", "reason": "seen by the instructor"},
            headers=instructor(api),
        )
        assert marked.status_code == 200, marked.text

    finalized = await api.client.post(
        f"/api/attendance/sessions/{session_id}/finalize", headers=instructor(api)
    )
    assert finalized.status_code == 200, finalized.text
    return str(session_id)


async def run_an_exam(api: Api, *, present: list[str], flag: str | None = None) -> str:
    """A real exam: start it, recognise `present`, close the grace window on the ticker."""
    known = await ids(api)
    async with api.app.state.db.sessionmaker() as session:
        sections = list(
            await session.scalars(
                select(CourseSection.id).where(CourseSection.course_id == known["course"])
            )
        )
    started = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(s) for s in sections],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
        headers=instructor(api),
    )
    assert started.status_code == 201, started.text
    exam_id = uuid.UUID(started.json()["exam"]["id"])

    async with api.app.state.db.sessionmaker() as session:
        exam = await session.get(ExamSession, exam_id)
        for number in present:
            await exam_service.record_recognition(
                session, exam, student_id=known[number], confidence=0.91, now=DURING_CLASS
            )
        if flag is not None:
            # What Phase 8's watcher writes when a condition has held long enough.
            session.add(
                ProctoringEvent(
                    exam_session_id=exam_id,
                    student_id=known[flag],
                    camera_id="user:USR-I1",
                    event_type=ProctoringEventType.PHONE_DETECTED,
                    confidence=0.77,
                    timestamp=DURING_CLASS + timedelta(minutes=30),
                    review_status=ProctoringReviewStatus.UNREVIEWED,
                )
            )
        await session.commit()

    async with api.app.state.db.sessionmaker() as session:
        await close_due_grace_windows(
            session,
            hub=api.app.state.event_hub,
            channels=api.app.state.channels,
            sessionmaker=api.app.state.db.sessionmaker,
            now=DURING_CLASS + timedelta(minutes=20),
        )
    return str(exam_id)


# -- A. the post-exam report ----------------------------------------------------------------------


async def test_the_post_exam_report_is_the_specs_three_lists(api: Api) -> None:
    exam_id = await run_an_exam(api, present=["S001"], flag="S001")
    response = await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))
    assert response.status_code == 200, response.text
    body = response.json()

    assert [s["student_number"] for s in body["present"]] == ["S001"]
    assert body["absent"], "everyone the camera never saw belongs in the absent list"
    assert "S001" not in [s["student_number"] for s in body["absent"]]
    # Spec §4.7 A: the present carry the moment they were detected.
    assert body["present"][0]["first_detected_at"] is not None
    assert body["present"][0]["confidence"] == pytest.approx(0.91)


async def test_a_flagged_student_carries_the_event_details_the_spec_asks_for(api: Api) -> None:
    exam_id = await run_an_exam(api, present=["S001"], flag="S001")
    body = (await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))).json()

    assert len(body["flagged"]) == 1
    flagged = body["flagged"][0]
    assert flagged["student_number"] == "S001"
    event = flagged["events"][0]
    # "event type, timestamp, confidence, and current review_status" (spec §4.7 A).
    assert event["event_type"] == "phone_detected"
    assert event["timestamp"]
    assert event["confidence"] == pytest.approx(0.77)
    assert event["review_status"] == "unreviewed"


async def test_the_report_reflects_a_review_rather_than_freezing_it(api: Api) -> None:
    """§4.7 says the report is a query. Confirming an event must change what it says."""
    exam_id = await run_an_exam(api, present=["S001"], flag="S001")
    first = (await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))).json()
    event_id = first["flagged"][0]["events"][0]["id"]

    reviewed = await api.client.patch(
        f"/api/exams/{exam_id}/events/{event_id}",
        json={"review_status": "dismissed"},
        headers=instructor(api),
    )
    assert reviewed.status_code == 200, reviewed.text

    again = (await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))).json()
    assert again["flagged"][0]["events"][0]["review_status"] == "dismissed"


async def test_an_event_tied_to_no_seat_is_still_shown(api: Api) -> None:
    """Phase 8 stores these with student_id = null. A report that dropped them would be the
    one place nobody ever finds out the camera saw something (D-REP-5)."""
    exam_id = await run_an_exam(api, present=["S001"])
    async with api.app.state.db.sessionmaker() as session:
        session.add(
            ProctoringEvent(
                exam_session_id=uuid.UUID(exam_id),
                student_id=None,
                camera_id="paired:back",
                event_type=ProctoringEventType.MULTIPLE_PERSONS,
                confidence=0.6,
                timestamp=DURING_CLASS + timedelta(minutes=40),
                review_status=ProctoringReviewStatus.UNREVIEWED,
            )
        )
        await session.commit()

    body = (await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))).json()
    assert len(body["unattributed"]) == 1
    assert body["unattributed"][0]["camera_id"] == "paired:back"
    assert body["flagged"] == [], "it belongs to nobody, so it is nobody's flag"


async def test_a_running_exam_says_its_register_is_not_settled(api: Api) -> None:
    """Readable during the exam — it is a query — but it must not imply the lists are final."""
    exam_id = await run_an_exam(api, present=["S001"])
    running = (
        await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))
    ).json()
    assert running["provisional"] is True, "the exam has not ended"

    ended = await api.client.post(f"/api/exams/{exam_id}/end", headers=instructor(api))
    assert ended.status_code == 200, ended.text
    after = (await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))).json()
    assert after["provisional"] is False


async def test_a_student_cannot_read_an_exam_report(api: Api) -> None:
    """It lists other students by name."""
    exam_id = await run_an_exam(api, present=["S001"])
    response = await api.client.get(
        f"/api/reports/exams/{exam_id}", headers=bearer(api.sis.student_token())
    )
    assert response.status_code == 403


async def test_an_exam_in_another_university_is_not_found(api: Api) -> None:
    exam_id = uuid.uuid4()
    response = await api.client.get(f"/api/reports/exams/{exam_id}", headers=instructor(api))
    assert response.status_code == 404


# -- B. the daily digest --------------------------------------------------------------------------


async def test_the_daily_digest_lists_who_was_absent_that_day(api: Api) -> None:
    await run_a_class(api, present=["S001"])
    known = await ids(api)
    response = await api.client.get(
        f"/api/reports/daily?course_id={known['course']}&date={CLASS_DAY.isoformat()}",
        headers=instructor(api),
    )
    assert response.status_code == 200, response.text
    body = response.json()

    numbers = [a["student_number"] for a in body["absences"]]
    assert numbers, "the roster minus the one present student"
    assert "S001" not in numbers
    assert body["sessions_finalized"] == 1
    assert body["sessions_awaiting_finalization"] == 0
    # An absence is never the AI's doing (D3).
    assert all(a["marked_by"].startswith("instructor:") for a in body["absences"])


async def test_an_unfinalized_session_contributes_no_absences_but_is_counted(api: Api) -> None:
    """Otherwise an empty digest cannot be told apart from 'you have not finished' (D-REP-4)."""
    current = await api.client.get("/api/attendance/current", headers=instructor(api))
    key = current.json()["session"]["key"]
    started = await api.client.post(
        "/api/attendance/sessions", json={"session_key": key}, headers=instructor(api)
    )
    assert started.status_code == 201

    known = await ids(api)
    body = (
        await api.client.get(
            f"/api/reports/daily?course_id={known['course']}&date={CLASS_DAY.isoformat()}",
            headers=instructor(api),
        )
    ).json()
    assert body["absences"] == []
    assert body["sessions_finalized"] == 0
    assert body["sessions_awaiting_finalization"] == 1


async def test_a_hand_marked_absence_in_a_draft_session_is_not_reported_yet(api: Api) -> None:
    """The one case where a draft session really does hold an `absent` row.

    An instructor can mark somebody absent while the session is still open, and then change
    their mind — that is the whole point of D3. Until they press Finalize the absence does not
    exist, so the digest must not report it, and the automation must not have counted it.
    """
    current = await api.client.get("/api/attendance/current", headers=instructor(api))
    key = current.json()["session"]["key"]
    started = await api.client.post(
        "/api/attendance/sessions", json={"session_key": key}, headers=instructor(api)
    )
    session_id = started.json()["session"]["id"]
    known = await ids(api)

    marked = await api.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{known['S001']}",
        json={"status": "absent", "reason": "not in the room"},
        headers=instructor(api),
    )
    assert marked.status_code == 200, marked.text
    assert marked.json()["status"] == "absent"

    body = (
        await api.client.get(
            f"/api/reports/daily?course_id={known['course']}&date={CLASS_DAY.isoformat()}",
            headers=instructor(api),
        )
    ).json()
    assert body["absences"] == [], "a draft absence is not an absence yet"
    assert body["sessions_awaiting_finalization"] == 1

    summary = (
        await api.client.get(
            f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert summary["rows"] == [], "and it does not count toward the semester either"


async def test_the_digest_for_a_quiet_day_is_empty(api: Api) -> None:
    await run_a_class(api, present=["S001"])
    known = await ids(api)
    body = (
        await api.client.get(
            f"/api/reports/daily?course_id={known['course']}&date=2026-09-22",
            headers=instructor(api),
        )
    ).json()
    assert body["absences"] == []
    assert body["sessions_finalized"] == 0
    assert body["sessions_awaiting_finalization"] == 0


async def test_a_course_the_instructor_does_not_teach_is_not_found(api: Api) -> None:
    async with api.app.state.db.sessionmaker() as session:
        other = await session.scalar(select(Course).where(Course.course_code == "CS401"))
    response = await api.client.get(
        f"/api/reports/daily?course_id={other.id}&date={CLASS_DAY.isoformat()}",
        headers=instructor(api),
    )
    assert response.status_code == 404, "I1 teaches CSIS222, not CS401"


async def test_a_director_sees_any_course_in_their_university(api: Api) -> None:
    async with api.app.state.db.sessionmaker() as session:
        other = await session.scalar(select(Course).where(Course.course_code == "CS401"))
    response = await api.client.get(
        f"/api/reports/daily?course_id={other.id}&date={CLASS_DAY.isoformat()}",
        headers=director(api),
    )
    assert response.status_code == 200, response.text


# -- C. the semester summary ----------------------------------------------------------------------


async def test_the_semester_summary_agrees_with_the_automations_own_count(api: Api) -> None:
    """The whole point of D-REP-2: this number and the warning letter's number are one number."""
    await run_a_class(api, present=["S001"])
    await run_an_exam(api, present=["S001"])
    known = await ids(api)

    body = (
        await api.client.get(
            f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert body["rows"], "students with at least one absence"

    async with api.app.state.db.sessionmaker() as session:
        for row in body["rows"]:
            expected = await absence_automation.final_absence_count(
                session,
                student_id=uuid.UUID(row["student_id"]),
                course_id=known["course"],
                semester_id=known["semester"],
            )
            assert row["absences"] == expected, row["name"]


async def test_the_summary_counts_a_missed_lecture_and_a_missed_exam_together(api: Api) -> None:
    await run_a_class(api, present=["S001"])
    await run_an_exam(api, present=["S001"])
    known = await ids(api)
    body = (
        await api.client.get(
            f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    # Somebody who missed both has two absences out of two occasions.
    row = next(r for r in body["rows"] if r["student_number"] != "S001")
    assert row["absences"] == 2
    assert row["occasions"] == 2
    assert row["attendance_rate"] == pytest.approx(0.0)


async def test_a_student_with_a_clean_record_is_not_listed(api: Api) -> None:
    """Spec §4.7 C asks for 'every student with ≥1 recorded absence' — not the whole roster."""
    await run_a_class(api, present=["S001"])
    known = await ids(api)
    body = (
        await api.client.get(
            f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert "S001" not in [r["student_number"] for r in body["rows"]]
    assert body["students_considered"] > len(body["rows"])


async def test_the_attendance_rate_uses_the_students_own_settled_records(api: Api) -> None:
    """A present mark and an absence make one of each: 50%, not 0% or 100% (D-REP-3)."""
    await run_a_class(api, present=["S001"])
    await run_an_exam(api, present=[])  # S001 misses the exam
    known = await ids(api)
    body = (
        await api.client.get(
            f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    row = next(r for r in body["rows"] if r["student_number"] == "S001")
    assert row["absences"] == 1
    assert row["occasions"] == 2
    assert row["attendance_rate"] == pytest.approx(0.5)


async def test_an_exam_still_in_its_grace_window_counts_for_nothing(api: Api) -> None:
    """A `pending` row means the window never closed: that exam decided nothing about anybody,
    so it must not appear in the denominator and make everyone's rate look worse."""
    await run_a_class(api, present=[])  # one absence each, one occasion each
    known = await ids(api)
    before = (
        await api.client.get(
            f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert all(row["occasions"] == 1 for row in before["rows"])

    # An exam that starts and stays open leaves every student `pending`.
    async with api.app.state.db.sessionmaker() as session:
        sections = list(
            await session.scalars(
                select(CourseSection.id).where(CourseSection.course_id == known["course"])
            )
        )
    started = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(s) for s in sections],
            "duration_minutes": 120,
            "grace_minutes": 60,
        },
        headers=instructor(api),
    )
    assert started.status_code == 201, started.text

    after = (
        await api.client.get(
            f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert all(row["occasions"] == 1 for row in after["rows"]), (
        "an unsettled exam is not an occasion"
    )
    assert [r["attendance_rate"] for r in after["rows"]] == [
        r["attendance_rate"] for r in before["rows"]
    ]


async def test_a_summary_before_anything_happened_is_empty_not_an_error(api: Api) -> None:
    known = await ids(api)
    response = await api.client.get(
        f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
        headers=instructor(api),
    )
    assert response.status_code == 200
    assert response.json()["rows"] == []


async def test_a_student_cannot_read_the_semester_summary(api: Api) -> None:
    known = await ids(api)
    response = await api.client.get(
        f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
        headers=bearer(api.sis.student_token()),
    )
    assert response.status_code == 403


# -- D. the historical dashboard ------------------------------------------------------------------


async def test_the_history_index_is_semester_then_course(api: Api) -> None:
    response = await api.client.get("/api/reports/history", headers=instructor(api))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["semesters"], "the seeded semester"
    codes = [c["course_code"] for c in body["semesters"][0]["courses"]]
    assert "CSIS222" in codes
    assert "CS401" not in codes, "I1 does not teach it"


async def test_a_director_sees_every_course_in_the_index(api: Api) -> None:
    body = (await api.client.get("/api/reports/history", headers=director(api))).json()
    codes = [c["course_code"] for c in body["semesters"][0]["courses"]]
    assert {"CSIS222", "CS401"} <= set(codes)


async def test_course_history_lists_past_exams_and_sessions(api: Api) -> None:
    await run_a_class(api, present=["S001"])
    exam_id = await run_an_exam(api, present=["S001"], flag="S001")
    known = await ids(api)

    body = (
        await api.client.get(
            f"/api/reports/history/course?course_id={known['course']}"
            f"&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert [e["id"] for e in body["exams"]] == [exam_id]
    assert body["exams"][0]["present_count"] == 1
    assert body["exams"][0]["flagged_count"] == 1
    assert len(body["sessions"]) == 1
    assert body["sessions"][0]["status"] == "finalized"
    assert body["sessions"][0]["present_count"] == 1
    assert body["sessions"][0]["absent_count"] >= 1


async def test_another_courses_exam_does_not_appear_in_this_courses_history(api: Api) -> None:
    """The drill-down is Semester → Course. An exam held for CS401 is not CSIS222's history."""
    async with api.app.state.db.sessionmaker() as session:
        other = await session.scalar(select(Course).where(Course.course_code == "CS401"))
        other_sections = list(
            await session.scalars(
                select(CourseSection.id).where(CourseSection.course_id == other.id)
            )
        )
    # The director may start it; I1 may not, which is the point.
    started = await api.client.post(
        "/api/exams",
        json={
            "section_ids": [str(s) for s in other_sections],
            "duration_minutes": 120,
            "grace_minutes": 15,
        },
        headers=director(api),
    )
    assert started.status_code == 201, started.text

    known = await ids(api)
    body = (
        await api.client.get(
            f"/api/reports/history/course?course_id={known['course']}"
            f"&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert body["exams"] == [], "CS401's exam belongs to CS401's history, not CSIS222's"


async def test_history_for_a_course_with_nothing_recorded_is_empty(api: Api) -> None:
    known = await ids(api)
    body = (
        await api.client.get(
            f"/api/reports/history/course?course_id={known['course']}"
            f"&semester_id={known['semester']}",
            headers=instructor(api),
        )
    ).json()
    assert body["exams"] == []
    assert body["sessions"] == []


# -- the student's own record ---------------------------------------------------------------------


async def test_a_student_sees_their_own_record(api: Api) -> None:
    await run_a_class(api, present=["S001"])
    response = await api.client.get("/api/me/records", headers=bearer(api.sis.student_token(1)))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["courses"], "the courses they are enrolled in"
    assert any(row["course"]["course_code"] == "CSIS222" for row in body["courses"])


async def test_a_students_record_is_their_own_and_not_a_neighbours(api: Api) -> None:
    """The endpoint takes no student id, so there is nothing for a caller to change — but the
    record it returns still has to be *theirs*.

    ST1 (S001) is the only student marked present, so their record and everybody else's differ:
    a record showing an absence here would be somebody else's.
    """
    await run_a_class(api, present=["S001"])
    body = (
        await api.client.get("/api/me/records", headers=bearer(api.sis.student_token(1)))
    ).json()

    assert [row["status"] for row in body["sessions"]] == ["present"]
    csis = next(row for row in body["courses"] if row["course"]["course_code"] == "CSIS222")
    assert csis["absences"] == 0, "ST1 was present; an absence here belongs to another student"
    assert csis["attendance_rate"] == pytest.approx(1.0)

    # And a classmate who was absent really does see something different.
    other = (
        await api.client.get("/api/me/records", headers=bearer(api.sis.student_token(2)))
    ).json()
    assert [row["status"] for row in other["sessions"]] == ["absent"]


async def test_the_payload_names_no_student_at_all(api: Api) -> None:
    """Not even their own id: there is nothing in it to correlate against anyone."""
    await run_a_class(api, present=["S001"])
    known = await ids(api)
    text = str(
        (await api.client.get("/api/me/records", headers=bearer(api.sis.student_token(1)))).json()
    )
    for number, value in known.items():
        if number in ("course", "semester"):
            continue
        assert str(value) not in text, f"{number}'s id appears in the payload"


async def test_a_students_own_absence_count_is_the_same_derived_number(api: Api) -> None:
    await run_a_class(api, present=[])  # ST1 is absent too
    known = await ids(api)
    body = (
        await api.client.get("/api/me/records", headers=bearer(api.sis.student_token(1)))
    ).json()
    row = next(r for r in body["courses"] if r["course"]["course_code"] == "CSIS222")

    async with api.app.state.db.sessionmaker() as session:
        expected = await absence_automation.final_absence_count(
            session,
            student_id=known["S001"],
            course_id=known["course"],
            semester_id=known["semester"],
        )
    assert row["absences"] == expected


async def test_a_draft_session_is_not_shown_to_the_student(api: Api) -> None:
    """A provisional 'absent' that later becomes present would tell them something untrue.

    The record really exists in the database by this point — the instructor marked it — so the
    filter is doing work rather than describing an empty set.
    """
    current = await api.client.get("/api/attendance/current", headers=instructor(api))
    key = current.json()["session"]["key"]
    started = await api.client.post(
        "/api/attendance/sessions", json={"session_key": key}, headers=instructor(api)
    )
    session_id = started.json()["session"]["id"]
    known = await ids(api)
    marked = await api.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{known['S001']}",
        json={"status": "absent", "reason": "not in the room"},
        headers=instructor(api),
    )
    assert marked.status_code == 200, marked.text

    body = (
        await api.client.get("/api/me/records", headers=bearer(api.sis.student_token(1)))
    ).json()
    assert body["sessions"] == [], "the instructor has not committed to this yet"
    assert all(row["absences"] == 0 for row in body["courses"])


async def test_an_instructor_has_no_student_record(api: Api) -> None:
    response = await api.client.get("/api/me/records", headers=instructor(api))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_a_student"


# -- reports never push anything (spec §4.7's whole reason for existing) --------------------------


async def test_reading_every_report_sends_nothing(api: Api) -> None:
    """§4.7 is defined against §4.5/§4.6: these are pulled, never pushed."""
    from app.models import NotificationLog

    await run_a_class(api, present=["S001"])
    exam_id = await run_an_exam(api, present=["S001"], flag="S001")
    known = await ids(api)

    async with api.app.state.db.sessionmaker() as session:
        before = len(list(await session.scalars(select(NotificationLog))))

    for url in (
        f"/api/reports/exams/{exam_id}",
        f"/api/reports/daily?course_id={known['course']}&date={CLASS_DAY.isoformat()}",
        f"/api/reports/semester?course_id={known['course']}&semester_id={known['semester']}",
        "/api/reports/history",
        f"/api/reports/history/course?course_id={known['course']}&semester_id={known['semester']}",
    ):
        assert (await api.client.get(url, headers=instructor(api))).status_code == 200, url
    assert (
        await api.client.get("/api/me/records", headers=bearer(api.sis.student_token(1)))
    ).status_code == 200

    async with api.app.state.db.sessionmaker() as session:
        after = len(list(await session.scalars(select(NotificationLog))))
    assert after == before, "reading a report must never send or queue a message"
