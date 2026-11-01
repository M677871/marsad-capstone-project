"""The report workspace — Overview, Attendance Matrix, Students, Exams, Sessions and exports.

Like `test_api_reports.py`, the records these read are produced by the platform itself: a class
is run and finalized through the real endpoints, an exam is run and its grace window closed by
the real ticker. The one exception is the cross-university test, which needs a second university
the fake SIS does not have.

What these defend:

* every official number is the one §4.6 acted on (`final_absence_counts`);
* a draft session is shown, marked, and counts for nothing;
* scope is enforced on the server for every endpoint, exports included;
* reading anything sends nothing, and a flag is never presented as a verdict;
* the number of queries a request makes does not grow with the roster.
"""

import io
import uuid
import zipfile
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import event, func, select

from app.core.audit.models import NotificationLog
from app.core.enums import (
    AttendanceSessionStatus,
    EnrollmentStatus,
    ExamStatus,
    SessionSource,
    StudentStatus,
)
from app.core.reference.models.academic import Course, CourseSection, SectionEnrollment, Semester
from app.core.reference.models.people import Student
from app.core.reference.models.tenant import University
from app.features.absence_automation import state_machine as absence_automation
from app.features.attendance.models import AttendanceSession
from app.features.proctoring.models import ExamSession
from app.features.reporting.workspace.services import export_service as export
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool
from tests.fake_sis import FakeSIS
from tests.test_api_reports import (
    CLASS_DAY,
    DURING_CLASS,
    director,
    ids,
    instructor,
    run_a_class,
    run_an_exam,
)


@pytest.fixture
async def api(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


def other_instructor(api: Api) -> dict[str, str]:
    """Teaches CS401 (section S3) and nothing of CSIS222."""
    return bearer(api.sis.instructor_token("I2"))


def a_student(api: Api) -> dict[str, str]:
    return bearer(api.sis.student_token(1))


async def scope(api: Api, **extra: str) -> dict[str, str]:
    known = await ids(api)
    return {"semester_id": str(known["semester"]), "course_id": str(known["course"]), **extra}


async def section_ids(api: Api) -> dict[str, uuid.UUID]:
    async with api.app.state.db.sessionmaker() as session:
        rows = await session.execute(select(CourseSection.sis_section_id, CourseSection.id))
        return dict(rows.tuples().all())


async def set_thresholds(api: Api, *, warning: int, drop: int, re_ask: int = 1) -> None:
    known = await ids(api)
    response = await api.client.put(
        f"/api/courses/{known['course']}/automation-config",
        json={"warning_threshold": warning, "drop_threshold": drop, "re_ask_interval": re_ask},
        headers=director(api),
    )
    assert response.status_code == 200, response.text


@pytest.fixture
async def ran(api: Api) -> dict[str, str]:
    """Warning at 1, drop at 2. One class with S001 present, then one exam with S001 present and
    flagged. S002 to S004 miss both: two official absences each, so a warning letter and then a
    drop prompt."""
    await set_thresholds(api, warning=1, drop=2)
    session_id = await run_a_class(api, present=["S001"])
    exam_id = await run_an_exam(api, present=["S001"], flag="S001")
    return {"session": session_id, "exam": exam_id}


def by_number(rows: list[dict[str, Any]], key: str = "student_number") -> dict[str, dict[str, Any]]:
    return {row[key]: row for row in rows}


async def get(api: Api, path: str, headers: dict[str, str], **params: Any) -> Any:
    response = await api.client.get(path, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# -- the filter -----------------------------------------------------------------------------------


async def test_the_section_filter_offers_only_the_callers_sections(api: Api, ran: Any) -> None:
    body = await get(api, "/api/reports/sections", instructor(api), **await scope(api))
    assert [s["section_name"] for s in body["sections"]] == ["A", "B"]


# -- overview -------------------------------------------------------------------------------------


async def test_the_overview_counts_what_happened(api: Api, ran: Any) -> None:
    body = await get(api, "/api/reports/overview", instructor(api), **await scope(api))
    assert body["students"] == 4
    assert body["dropped_students"] == 0
    assert body["sessions_finalized"] == 1
    assert body["sessions_unfinalized"] == 0
    assert body["exams"] == 1
    # One present out of four settled records in the one finalized session.
    assert body["records_settled"] == 4
    assert body["attendance_rate"] == 0.25
    assert body["at_or_above_warning"] == 3
    assert body["at_or_above_drop"] == 3
    assert body["pending_drop_decisions"] == 3
    assert body["failed_drop_decisions"] == 0
    assert body["events_awaiting_review"] == 1
    assert body["thresholds"] == {"warning": 1, "drop": 2, "re_ask": 1, "is_default": False}


async def test_a_section_filter_narrows_the_overview(api: Api, ran: Any) -> None:
    sections = await section_ids(api)
    body = await get(
        api,
        "/api/reports/overview",
        instructor(api),
        **await scope(api, section_id=str(sections["S1"])),
    )
    assert body["students"] == 2  # ST1 and ST2
    assert body["records_settled"] == 2
    assert body["attendance_rate"] == 0.5
    assert body["at_or_above_drop"] == 1  # ST2 only
    assert body["pending_drop_decisions"] == 1


# -- students -------------------------------------------------------------------------------------


async def test_every_students_count_is_the_automations_own(api: Api, ran: Any) -> None:
    """The table's absences are `final_absence_counts`, and it agrees with the single-student
    form §4.6 calls — one definition, read two ways (D-REP-2)."""
    body = await get(api, "/api/reports/students", director(api), **await scope(api))
    known = await ids(api)
    async with api.app.state.db.sessionmaker() as session:
        batched = await absence_automation.final_absence_counts(
            session,
            student_ids=[known[f"S00{n}"] for n in range(1, 5)],
            course_id=known["course"],
            semester_id=known["semester"],
        )
        for row in body["rows"]:
            student_id = uuid.UUID(row["student_id"])
            single = await absence_automation.final_absence_count(
                session,
                student_id=student_id,
                course_id=known["course"],
                semester_id=known["semester"],
            )
            assert row["absences"] == single == batched[student_id]
    assert {r["student_number"]: r["absences"] for r in body["rows"]} == {
        "S001": 0,
        "S002": 2,
        "S003": 2,
        "S004": 2,
    }


async def test_the_batched_count_of_nobody_is_empty(api: Api) -> None:
    known = await ids(api)
    async with api.app.state.db.sessionmaker() as session:
        assert (
            await absence_automation.final_absence_counts(
                session, student_ids=[], course_id=known["course"], semester_id=known["semester"]
            )
            == {}
        )


async def test_the_students_table_carries_each_students_record(api: Api, ran: Any) -> None:
    rows = by_number(
        (await get(api, "/api/reports/students", instructor(api), **await scope(api)))["rows"]
    )
    seen, missed = rows["S001"], rows["S002"]

    assert seen["sessions_attended"] == 1
    assert seen["absences"] == 0
    assert seen["occasions"] == 2  # the class and the exam
    assert seen["attendance_rate"] == 1.0
    assert seen["threshold_status"] == "ok"
    assert seen["flags"] == 1
    assert seen["flags_unreviewed"] == 1
    assert seen["last_seen"] is not None
    assert seen["warning_sent_at"] is None
    assert seen["drop_prompt_status"] is None

    assert missed["sessions_attended"] == 0
    assert missed["absences"] == 2
    assert missed["attendance_rate"] == 0.0
    assert missed["threshold_status"] == "drop"
    assert missed["warning_sent_at"] is not None
    assert missed["drop_prompt_status"] == "pending"
    assert missed["drop_prompts"] == 1
    assert missed["exam_absences"] == 1
    assert missed["flags"] == 0
    assert missed["last_seen"] is None
    assert missed["section_name"] == "A"
    assert missed["enrollment_status"] == "enrolled"


async def test_the_students_table_sorts_searches_filters_and_pages_on_the_server(
    api: Api, ran: Any
) -> None:
    base = await scope(api)
    headers = instructor(api)

    by_absence = await get(
        api, "/api/reports/students", headers, **base, sort="absences", dir="desc"
    )
    assert [r["absences"] for r in by_absence["rows"]] == [2, 2, 2, 0]

    found = await get(api, "/api/reports/students", headers, **base, q="s003")
    assert found["total"] == 1
    assert found["rows"][0]["student_number"] == "S003"

    at_risk = await get(api, "/api/reports/students", headers, **base, status="at_risk")
    assert at_risk["total"] == 3

    first = await get(api, "/api/reports/students", headers, **base, page_size=2)
    second = await get(api, "/api/reports/students", headers, **base, page_size=2, page=2)
    assert first["total"] == second["total"] == 4
    assert len(first["rows"]) == len(second["rows"]) == 2
    first_ids = {r["student_id"] for r in first["rows"]}
    assert first_ids.isdisjoint(r["student_id"] for r in second["rows"])

    past_the_end = await get(api, "/api/reports/students", headers, **base, page_size=2, page=99)
    assert past_the_end["page"] == 2

    unknown_sort = await get(api, "/api/reports/students", headers, **base, sort="nonsense")
    assert [r["student_number"] for r in unknown_sort["rows"]] == ["S001", "S002", "S003", "S004"]

    too_big = await api.client.get(
        "/api/reports/students", params={**base, "page_size": 1000}, headers=headers
    )
    assert too_big.status_code == 422


# -- the matrix -----------------------------------------------------------------------------------


async def test_the_matrix_is_students_by_sessions(api: Api, ran: Any) -> None:
    body = await get(api, "/api/reports/matrix", instructor(api), **await scope(api))
    [column] = body["sessions"]
    assert column["session_id"] == ran["session"]
    assert column["finalized"] is True
    assert column["section_names"] == ["A", "B"]

    rows = {row["student"]["student_number"]: row for row in body["rows"]}
    [seen] = rows["S001"]["cells"]
    [missed] = rows["S002"]["cells"]

    # S001 was marked present by hand: an override, with who did it.
    assert seen["status"] == "present"
    assert seen["overridden"] is True
    assert seen["review_status"] == "overridden"
    assert seen["marked_by"] == "instructor"
    assert seen["marked_by_name"] == "Ian One"
    # S002 was recorded absent by Finalize: the instructor's act, but not an override.
    assert missed["status"] == "absent"
    assert missed["overridden"] is False
    assert missed["review_status"] == "confirmed"
    assert missed["timestamp"] is not None

    assert rows["S002"]["student"]["absences"] == 2  # the session and the exam
    assert rows["S002"]["student"]["threshold_status"] == "drop"
    assert all(row["in_session"] == [True] for row in body["rows"])


async def test_a_draft_session_is_shown_but_counts_for_nothing(api: Api) -> None:
    """Started and marked, never finalized: a column, flagged as a draft, and no absence."""
    current = await api.client.get("/api/attendance/current", headers=instructor(api))
    started = await api.client.post(
        "/api/attendance/sessions",
        json={"session_key": current.json()["session"]["key"]},
        headers=instructor(api),
    )
    session_id = started.json()["session"]["id"]
    known = await ids(api)
    marked = await api.client.patch(
        f"/api/attendance/sessions/{session_id}/records/{known['S002']}",
        json={"status": "absent", "reason": "not here"},
        headers=instructor(api),
    )
    assert marked.status_code == 200, marked.text

    body = await get(api, "/api/reports/matrix", instructor(api), **await scope(api))
    [column] = body["sessions"]
    assert column["finalized"] is False
    assert column["status"] == "active"
    row = next(r for r in body["rows"] if r["student"]["student_number"] == "S002")
    assert row["cells"][0]["status"] == "absent"
    assert row["student"]["absences"] == 0

    overview = await get(api, "/api/reports/overview", instructor(api), **await scope(api))
    assert overview["sessions_finalized"] == 0
    assert overview["sessions_unfinalized"] == 1
    assert overview["attendance_rate"] is None
    assert overview["at_or_above_warning"] == 0


# -- one student ----------------------------------------------------------------------------------


async def test_a_students_detail_is_their_whole_record(api: Api, ran: Any) -> None:
    known = await ids(api)
    body = await get(
        api, f"/api/reports/students/{known['S002']}", instructor(api), **await scope(api)
    )
    assert body["student"]["absences"] == 2

    [entry] = body["timeline"]
    assert entry["session"]["session_id"] == ran["session"]
    assert entry["cell"]["status"] == "absent"

    [prompt] = body["prompts"]
    assert prompt["status"] == "pending"
    assert prompt["absence_count"] == 2

    notices = body["notifications"]
    assert {n["type"] for n in notices} == {"absence_warning", "exam_absence"}
    assert {n["channel"] for n in notices} == {"email", "whatsapp"}
    assert {n["recipient_type"] for n in notices} == {"student", "instructor"}
    # No channel is configured in tests: nothing may claim to have been sent.
    assert all(n["status"] != "sent" for n in notices)

    [exam] = body["exams"]
    assert exam["exam_id"] == ran["exam"]
    assert exam["result"] == "absent"
    assert exam["events"] == []

    assert body["overrides"] == []
    assert body["count_at_last_no"] is None


async def test_an_override_appears_in_the_students_history(api: Api, ran: Any) -> None:
    known = await ids(api)
    body = await get(
        api, f"/api/reports/students/{known['S001']}", instructor(api), **await scope(api)
    )
    [override] = body["overrides"]
    assert override["action_type"] == "attendance_override"
    assert override["new"] == "present"
    assert override["performed_by_name"] == "Ian One"
    assert override["session_id"] == ran["session"]
    [exam] = body["exams"]
    assert exam["result"] == "present"
    [flag] = exam["events"]
    assert flag["event_type"] == "phone_detected"
    assert flag["review_status"] == "unreviewed"


# -- exams ----------------------------------------------------------------------------------------


async def test_the_exam_list_counts_each_exam(api: Api, ran: Any) -> None:
    body = await get(api, "/api/reports/exams", instructor(api), **await scope(api))
    [exam] = body["rows"]
    assert exam["exam_id"] == ran["exam"]
    assert (exam["roster"], exam["present"], exam["absent"], exam["pending"]) == (4, 1, 3, 0)
    assert exam["flagged_students"] == 1
    assert exam["events_unreviewed"] == 1
    assert exam["section_names"] == ["A", "B"]


async def test_the_post_exam_table_groups_present_absent_and_flagged(api: Api, ran: Any) -> None:
    path = f"/api/reports/exams/{ran['exam']}/students"
    everyone = await get(api, path, instructor(api))
    assert everyone["groups"] == {"all": 4, "present": 1, "absent": 3, "flagged": 1}
    assert everyone["unattributed"] == []

    flagged = await get(api, path, instructor(api), group="flagged")
    [row] = flagged["rows"]
    assert row["student_number"] == "S001"
    assert row["result"] == "present"
    assert row["arrival"] is not None
    assert row["seat_zone"] is None  # never stored, so never invented
    assert row["flag_types"] == ["phone_detected"]
    assert (row["unreviewed"], row["confirmed"], row["dismissed"]) == (1, 0, 0)
    [flag] = row["events"]
    assert flag["review_status"] == "unreviewed"

    absent = await get(api, path, instructor(api), group="absent")
    assert sorted(r["student_number"] for r in absent["rows"]) == ["S002", "S003", "S004"]
    assert all(r["arrival"] is None for r in absent["rows"])

    text = (await api.client.get(path, headers=instructor(api))).text.casefold()
    assert not any(word in text for word in ("cheat", "violation", "caught", "guilty"))


# -- sessions -------------------------------------------------------------------------------------


async def test_the_sessions_table_and_one_session_in_full(api: Api, ran: Any) -> None:
    body = await get(api, "/api/reports/sessions", instructor(api), **await scope(api))
    [row] = body["rows"]
    assert row["session"]["session_id"] == ran["session"]
    assert row["session"]["status"] == "finalized"
    assert (row["present"], row["absent"]) == (1, 3)
    assert row["finalized_by_name"] == "Ian One"
    assert row["finalized_at"] is not None

    detail = await get(api, f"/api/reports/sessions/{ran['session']}/students", instructor(api))
    assert detail["session"]["present"] == 1
    rows = by_number(detail["rows"])
    assert rows["S001"]["cell"]["overridden"] is True
    assert rows["S004"]["cell"]["status"] == "absent"


# -- exports --------------------------------------------------------------------------------------


async def test_an_export_is_the_view_as_a_file(api: Api, ran: Any) -> None:
    base = await scope(api)
    response = await api.client.get(
        "/api/reports/export/students", params={**base, "q": "S002"}, headers=instructor(api)
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert disposition.endswith('.csv"')
    assert response.headers["cache-control"] == "no-store"
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("Student number,Name,Section")
    assert len(lines) == 2  # the search applied
    assert "S002" in lines[1]

    narrow = await api.client.get(
        "/api/reports/export/students",
        params={**base, "columns": "name,absences"},
        headers=instructor(api),
    )
    assert narrow.content.decode("utf-8-sig").splitlines()[0] == "Name,Absences (official)"

    workbook = await api.client.get(
        "/api/reports/export/matrix", params={**base, "format": "xlsx"}, headers=instructor(api)
    )
    assert workbook.headers["content-type"] == export.XLSX_MEDIA_TYPE
    with zipfile.ZipFile(io.BytesIO(workbook.content)) as archive:
        strings = archive.read("xl/sharedStrings.xml").decode()
    assert "Present (overridden)" in strings
    assert "Absences (official)" in strings


async def test_the_ui_can_read_the_exports_file_name(api: Api, ran: Any) -> None:
    """The UI fetches an export cross-origin; a browser shows it Content-Disposition — the file
    name — only if CORS exposes it."""
    response = await api.client.get(
        "/api/reports/export/students",
        params=await scope(api),
        headers={**instructor(api), "Origin": api.settings.cors_origins[0]},
    )
    assert response.status_code == 200
    exposed = response.headers["access-control-expose-headers"].casefold()
    assert "content-disposition" in exposed


async def test_every_view_exports(api: Api, ran: Any) -> None:
    base = await scope(api)
    for path, params in [
        ("/api/reports/export/matrix", base),
        ("/api/reports/export/sessions", base),
        ("/api/reports/export/exams", base),
        (f"/api/reports/exams/{ran['exam']}/export", {"group": "flagged"}),
        (f"/api/reports/sessions/{ran['session']}/export", {}),
    ]:
        response = await api.client.get(path, params=params, headers=instructor(api))
        assert response.status_code == 200, (path, response.text)
        assert len(response.content.decode("utf-8-sig").splitlines()) >= 2, path
    flagged = await api.client.get(
        f"/api/reports/exams/{ran['exam']}/export",
        params={"group": "flagged"},
        headers=instructor(api),
    )
    assert flagged.content.decode("utf-8-sig").count("\n") == 2  # header + S001


def test_a_value_that_looks_like_a_formula_stays_text() -> None:
    columns = [export.Column("name", "Name", lambda row: row)]
    csv_bytes, _ = export.render("csv", "Test", columns, ["=HYPERLINK(1)", "+1", "Plain"])
    assert csv_bytes.decode("utf-8-sig").splitlines() == ["Name", "'=HYPERLINK(1)", "'+1", "Plain"]

    xlsx_bytes, _ = export.render("xlsx", "Test", columns, ["=1+1"])
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml").decode()
        strings = archive.read("xl/sharedStrings.xml").decode()
    assert "<f>" not in sheet
    assert "'=1+1" in strings


# -- access, on the server, for every endpoint ----------------------------------------------------


def workspace_paths(
    base: dict[str, str], ran: dict[str, str], student_id: uuid.UUID
) -> list[tuple[str, dict[str, str]]]:
    return [
        ("/api/reports/sections", base),
        ("/api/reports/overview", base),
        ("/api/reports/matrix", base),
        ("/api/reports/students", base),
        (f"/api/reports/students/{student_id}", base),
        ("/api/reports/exams", base),
        (f"/api/reports/exams/{ran['exam']}/students", {}),
        ("/api/reports/sessions", base),
        (f"/api/reports/sessions/{ran['session']}/students", {}),
        ("/api/reports/export/students", base),
        ("/api/reports/export/matrix", base),
        ("/api/reports/export/sessions", base),
        ("/api/reports/export/exams", base),
        (f"/api/reports/exams/{ran['exam']}/export", {}),
        (f"/api/reports/sessions/{ran['session']}/export", {}),
    ]


async def test_a_student_can_read_none_of_it_not_even_their_own_row(api: Api, ran: Any) -> None:
    known = await ids(api)
    for path, params in workspace_paths(await scope(api), ran, known["S001"]):
        response = await api.client.get(path, params=params, headers=a_student(api))
        assert response.status_code == 403, path


async def test_a_student_cannot_read_another_students_record(api: Api, ran: Any) -> None:
    known = await ids(api)
    response = await api.client.get(
        f"/api/reports/students/{known['S002']}", params=await scope(api), headers=a_student(api)
    )
    assert response.status_code == 403
    # Their own record is /api/me/records, which names nobody else.
    mine = await api.client.get("/api/me/records", headers=a_student(api))
    assert "S002" not in mine.text


async def test_an_instructor_cannot_read_a_course_they_do_not_teach(api: Api, ran: Any) -> None:
    known = await ids(api)
    for path, params in workspace_paths(await scope(api), ran, known["S001"]):
        response = await api.client.get(path, params=params, headers=other_instructor(api))
        assert response.status_code == 404, path


async def test_an_instructor_cannot_filter_to_another_instructors_section(
    api: Api, ran: Any
) -> None:
    sections = await section_ids(api)
    for path in ("/api/reports/overview", "/api/reports/students", "/api/reports/export/students"):
        response = await api.client.get(
            path, params=await scope(api, section_id=str(sections["S3"])), headers=instructor(api)
        )
        assert response.status_code == 404, path


async def test_a_student_outside_the_course_is_not_found(api: Api, ran: Any) -> None:
    """I2 teaches CS401 (ST1 and ST3). ST2 is not on it, so I2 cannot open ST2 there."""
    known = await ids(api)
    async with api.app.state.db.sessionmaker() as session:
        cs401 = await session.scalar(select(Course.id).where(Course.course_code == "CS401"))
    response = await api.client.get(
        f"/api/reports/students/{known['S002']}",
        params={"semester_id": str(known["semester"]), "course_id": str(cs401)},
        headers=other_instructor(api),
    )
    assert response.status_code == 404


async def test_a_director_sees_every_section(api: Api, ran: Any) -> None:
    body = await get(api, "/api/reports/students", director(api), **await scope(api))
    assert body["total"] == 4
    sections = await get(api, "/api/reports/sections", director(api), **await scope(api))
    assert len(sections["sections"]) == 2


async def test_another_universitys_records_are_not_found(api: Api, ran: Any) -> None:
    now = DURING_CLASS
    async with api.app.state.db.sessionmaker() as session:
        other = University(sis_university_id="U2", name="Elsewhere", timezone="UTC", is_active=True)
        session.add(other)
        await session.flush()
        semester = Semester(
            university_id=other.id,
            sis_semester_id="SEM-U2",
            name="Fall",
            start_date=date(2026, 9, 1),
            end_date=date(2026, 12, 31),
            synced_at=now,
        )
        course = Course(
            university_id=other.id,
            sis_course_id="C-U2",
            course_code="X100",
            course_name="Elsewhere",
            synced_at=now,
        )
        session.add_all([semester, course])
        await session.flush()
        section = CourseSection(
            university_id=other.id,
            sis_section_id="S-U2",
            course_id=course.id,
            semester_id=semester.id,
            section_name="A",
            synced_at=now,
        )
        student = Student(
            university_id=other.id,
            sis_student_id="ST-U2",
            sis_user_id="USR-U2",
            name="Someone Else",
            student_number="X001",
            email="x@u2.example",
            status=StudentStatus.ACTIVE,
            synced_at=now,
        )
        session.add_all([section, student])
        await session.flush()
        session.add(
            SectionEnrollment(
                section_id=section.id,
                student_id=student.id,
                status=EnrollmentStatus.ENROLLED,
                first_synced_at=now,
                synced_at=now,
            )
        )
        attendance = AttendanceSession(
            university_id=other.id,
            course_id=course.id,
            section_ids=[section.id],
            source=SessionSource.ADHOC,
            session_date=CLASS_DAY,
            start_time=now,
            end_time=now + timedelta(hours=1),
            status=AttendanceSessionStatus.FINALIZED,
            started_by="USR-X",
        )
        exam = ExamSession(
            university_id=other.id,
            course_section_ids=[section.id],
            created_by="USR-X",
            start_time=now,
            scheduled_end=now + timedelta(hours=2),
            grace_minutes=15,
            status=ExamStatus.ENDED,
        )
        session.add_all([attendance, exam])
        await session.commit()
        foreign = {
            "semester_id": str(semester.id),
            "course_id": str(course.id),
            "session": str(attendance.id),
            "exam": str(exam.id),
            "student": str(student.id),
        }

    ours = await scope(api)
    elsewhere = {"semester_id": foreign["semester_id"], "course_id": foreign["course_id"]}
    for headers in (director(api), instructor(api)):
        for path, params in [
            ("/api/reports/overview", elsewhere),
            ("/api/reports/students", elsewhere),
            ("/api/reports/export/students", elsewhere),
            (f"/api/reports/sessions/{foreign['session']}/students", {}),
            (f"/api/reports/exams/{foreign['exam']}/students", {}),
            (f"/api/reports/students/{foreign['student']}", await scope(api)),
            # Their course in our semester, and our course in their semester.
            ("/api/reports/overview", {**ours, "course_id": foreign["course_id"]}),
            ("/api/reports/overview", {**ours, "semester_id": foreign["semester_id"]}),
        ]:
            response = await api.client.get(path, params=params, headers=headers)
            assert response.status_code == 404, (path, response.text)


# -- dates: the university's calendar, on a frozen clock -------------------------------------------


async def test_a_date_range_narrows_sessions_and_exams_but_not_the_official_count(
    api: Api, ran: Any
) -> None:
    on_the_day = await scope(api, **{"from": CLASS_DAY.isoformat(), "to": CLASS_DAY.isoformat()})
    after = await scope(api, **{"from": (CLASS_DAY + timedelta(days=1)).isoformat()})
    before = await scope(api, **{"to": (CLASS_DAY - timedelta(days=1)).isoformat()})

    matrix_on_the_day = await get(api, "/api/reports/matrix", instructor(api), **on_the_day)
    assert len(matrix_on_the_day["sessions"]) == 1
    assert (await get(api, "/api/reports/exams", instructor(api), **on_the_day))["total"] == 1
    for outside in (after, before):
        matrix = await get(api, "/api/reports/matrix", instructor(api), **outside)
        assert matrix["sessions"] == []
        assert (await get(api, "/api/reports/exams", instructor(api), **outside))["total"] == 0
        # The official figure is the semester's, whatever the range.
        row = next(r for r in matrix["rows"] if r["student"]["student_number"] == "S002")
        assert row["student"]["absences"] == 2

    backwards = await api.client.get(
        "/api/reports/overview",
        params=await scope(api, **{"from": "2026-09-22", "to": "2026-09-21"}),
        headers=instructor(api),
    )
    assert backwards.status_code == 422
    assert backwards.json()["error"]["code"] == "invalid_date_range"


async def test_an_exams_date_is_the_universitys_local_day(fake_sis: FakeSIS) -> None:
    """22:30 UTC on the 21st is 01:30 on the 22nd in Beirut: the exam belongs to the 22nd."""
    late = datetime(2026, 9, 21, 22, 30, tzinfo=UTC)
    async for context in build_api(make_settings(), fake_sis, now=late):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        known = await ids(context)
        sections = await section_ids(context)
        started = await context.client.post(
            "/api/exams",
            json={
                "section_ids": [str(sections["S1"]), str(sections["S2"])],
                "duration_minutes": 60,
                "grace_minutes": 10,
            },
            headers=instructor(context),
        )
        assert started.status_code == 201, started.text
        base = {"semester_id": str(known["semester"]), "course_id": str(known["course"])}
        day_22 = {**base, "from": "2026-09-22", "to": "2026-09-22"}
        day_21 = {**base, "from": "2026-09-21", "to": "2026-09-21"}
        on_22 = await get(context, "/api/reports/exams", instructor(context), **day_22)
        on_21 = await get(context, "/api/reports/exams", instructor(context), **day_21)
        assert on_22["total"] == 1
        assert on_21["total"] == 0


# -- reading is only reading -----------------------------------------------------------------------


async def test_reading_the_whole_workspace_sends_nothing(api: Api, ran: Any) -> None:
    async def notices() -> int:
        async with api.app.state.db.sessionmaker() as session:
            return int(await session.scalar(select(func.count(NotificationLog.id))) or 0)

    before = await notices()
    known = await ids(api)
    for path, params in workspace_paths(await scope(api), ran, known["S002"]):
        response = await api.client.get(path, params=params, headers=instructor(api))
        assert response.status_code == 200, path
    assert await notices() == before


@contextmanager
def counting_queries(api: Api) -> Iterator[list[str]]:
    statements: list[str] = []
    engine = api.app.state.db.engine.sync_engine

    def count(*args: Any) -> None:
        statements.append(args[2])

    event.listen(engine, "before_cursor_execute", count)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", count)


async def test_the_queries_a_page_makes_do_not_grow_with_the_roster(api: Api, ran: Any) -> None:
    """Two students (one section) and four (the course) cost the same number of queries: every
    per-student figure is read for the whole set at once."""
    sections = await section_ids(api)
    one_section = await scope(api, section_id=str(sections["S1"]))
    whole_course = await scope(api)
    for path in ("/api/reports/students", "/api/reports/matrix", "/api/reports/overview"):
        with counting_queries(api) as small:
            await get(api, path, instructor(api), **one_section)
        with counting_queries(api) as large:
            await get(api, path, instructor(api), **whole_course)
        assert len(small) == len(large), path
