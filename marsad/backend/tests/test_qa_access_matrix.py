"""QA T1/T2/S1: every route admits exactly the roles the RBAC matrix names, and one university
can reach none of another's records.

The expected access is written from the RBAC matrix in marsad/docs/README.md, not read from the
code, so a guard that drifts from the documented matrix fails here. The table must also list
exactly the API's own routes, so a new route needs a deliberate entry (as PUBLIC_ROUTES does in
test_security.py).
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.features.absence_automation import DropPromptStatus
from app.features.proctoring import ProctoringEventType
from app.shared.models_registry import (
    Course,
    CourseSection,
    DropDecisionPrompt,
    ProctoringEvent,
    Student,
    University,
)
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import StubInferencePool
from tests.fake_sis import FakeSIS

PUBLIC = frozenset({"public"})
ADMIN = frozenset({"admin"})
DIRECTOR = frozenset({"director"})
TEACHING = frozenset({"director", "instructor"})
UNIVERSITY = frozenset({"director", "instructor", "student"})
STUDENT = frozenset({"student"})

# One entry per route, from the documented permission it serves (marsad/docs/README.md).
ACCESS: dict[tuple[str, str], frozenset[str]] = {
    # Sign in on Marsad's page; health; pairing a room camera (a device credential, not a login).
    ("GET", "/api/health"): PUBLIC,
    ("POST", "/api/auth/login"): PUBLIC,
    ("POST", "/api/admin/auth/login"): PUBLIC,
    ("POST", "/api/exams/pair"): PUBLIC,
    # See university data (each role scoped to its own sections or record).
    ("GET", "/api/me"): UNIVERSITY,
    ("GET", "/api/branding"): UNIVERSITY,
    ("GET", "/api/sections"): UNIVERSITY,
    ("GET", "/api/dashboard/today"): UNIVERSITY,
    ("GET", "/api/adhoc-sessions"): UNIVERSITY,
    # Reports: a student's own record only (teaching roles read /api/reports/*).
    ("GET", "/api/me/records"): STUDENT,
    # Read course absence thresholds: director, instructor, student.
    ("GET", "/api/courses/{course_id}/automation-config"): UNIVERSITY,
    # Change course absence thresholds: director.
    ("PUT", "/api/courses/{course_id}/automation-config"): DIRECTOR,
    # Enroll, verify, remove faces: director.
    ("GET", "/api/students"): DIRECTOR,
    ("POST", "/api/students/{student_id}/face-enrollment"): DIRECTOR,
    ("POST", "/api/students/{student_id}/face-enrollment/verify"): DIRECTOR,
    ("DELETE", "/api/students/{student_id}/face-enrollment"): DIRECTOR,
    # Sync from the SIS: director (own university); the admin's own route is below.
    ("POST", "/api/sync"): DIRECTOR,
    # Take attendance, Finalize, extra sessions: director, instructor.
    ("GET", "/api/attendance/current"): TEACHING,
    ("POST", "/api/adhoc-sessions"): TEACHING,
    ("DELETE", "/api/adhoc-sessions/{adhoc_id}"): TEACHING,
    ("POST", "/api/attendance/sessions"): TEACHING,
    ("GET", "/api/attendance/sessions/{session_id}"): TEACHING,
    ("POST", "/api/attendance/sessions/{session_id}/end"): TEACHING,
    ("GET", "/api/attendance/pending-finalization"): TEACHING,
    ("POST", "/api/attendance/sessions/{session_id}/finalize"): TEACHING,
    ("PATCH", "/api/attendance/sessions/{session_id}/records/{student_id}"): TEACHING,
    ("POST", "/api/attendance/sessions/{session_id}/suggestions/{student_id}"): TEACHING,
    ("POST", "/api/attendance/sessions/{session_id}/records/{student_id}/confirm"): TEACHING,
    # Answer drop prompts, live events, notification log: director, instructor.
    ("GET", "/api/drop-prompts"): TEACHING,
    ("POST", "/api/drop-prompts/{prompt_id}/decision"): TEACHING,
    ("GET", "/api/notifications"): TEACHING,
    ("GET", "/api/notifications/channels"): TEACHING,
    ("POST", "/api/notifications/{notification_id}/retry"): TEACHING,
    # Start, settle, end exams; flag incidents; issue camera codes: director, instructor.
    ("POST", "/api/exams"): TEACHING,
    ("GET", "/api/exams"): TEACHING,
    ("GET", "/api/exams/awaiting-review"): TEACHING,
    ("GET", "/api/exams/{exam_id}"): TEACHING,
    ("POST", "/api/exams/{exam_id}/close-grace"): TEACHING,
    ("POST", "/api/exams/{exam_id}/end"): TEACHING,
    ("POST", "/api/exams/{exam_id}/camera-codes"): TEACHING,
    ("GET", "/api/exams/{exam_id}/camera-codes"): TEACHING,
    ("POST", "/api/exams/{exam_id}/flags"): TEACHING,
    # Confirm or dismiss flags: director, instructor.
    ("GET", "/api/exams/{exam_id}/events"): TEACHING,
    ("PATCH", "/api/exams/{exam_id}/events/{event_id}"): TEACHING,
    # Watch evidence clips: director, instructor (never a student).
    ("GET", "/api/proctoring/clip-policy"): TEACHING,
    ("GET", "/api/exams/{exam_id}/events/{event_id}/clip"): TEACHING,
    ("GET", "/api/exams/{exam_id}/events/{event_id}/clip/stream"): TEACHING,
    # Reports and exports: director, instructor (a student's own record is /api/me/records).
    ("GET", "/api/reports/sections"): TEACHING,
    ("GET", "/api/reports/overview"): TEACHING,
    ("GET", "/api/reports/matrix"): TEACHING,
    ("GET", "/api/reports/students"): TEACHING,
    ("GET", "/api/reports/students/{student_id}"): TEACHING,
    ("GET", "/api/reports/exams"): TEACHING,
    ("GET", "/api/reports/exams/{exam_id}/students"): TEACHING,
    ("GET", "/api/reports/sessions"): TEACHING,
    ("GET", "/api/reports/sessions/{session_id}/students"): TEACHING,
    ("GET", "/api/reports/export/students"): TEACHING,
    ("GET", "/api/reports/export/matrix"): TEACHING,
    ("GET", "/api/reports/export/sessions"): TEACHING,
    ("GET", "/api/reports/export/exams"): TEACHING,
    ("GET", "/api/reports/exams/{exam_id}/export"): TEACHING,
    ("GET", "/api/reports/sessions/{session_id}/export"): TEACHING,
    ("GET", "/api/reports/exams/{exam_id}"): TEACHING,
    ("GET", "/api/reports/daily"): TEACHING,
    ("GET", "/api/reports/semester"): TEACHING,
    ("GET", "/api/reports/history"): TEACHING,
    ("GET", "/api/reports/history/course"): TEACHING,
    # Platform Admin: universities (onboard, activate, deactivate, timezone, sync) and accounts.
    ("GET", "/api/admin/universities"): ADMIN,
    ("POST", "/api/admin/universities"): ADMIN,
    ("PATCH", "/api/admin/universities/{university_id}"): ADMIN,
    ("POST", "/api/admin/universities/{university_id}/sync"): ADMIN,
    ("GET", "/api/admin/accounts"): ADMIN,
    ("POST", "/api/admin/accounts"): ADMIN,
    ("GET", "/api/admin/account"): ADMIN,
    ("PATCH", "/api/admin/account"): ADMIN,
    ("POST", "/api/admin/account/password"): ADMIN,
}

DURING_CLASS = datetime(2026, 9, 21, 5, 30, tzinfo=UTC)

# A refusal says why: "forbidden", or a code naming the rule where the route has its own.
REFUSAL_CODE = {("GET", "/api/me/records"): "not_a_student"}


def _concrete(path: str) -> str:
    for part in path.split("/"):
        if part.startswith("{") and part.endswith("}"):
            path = path.replace(part, str(uuid.uuid4()))
    return path


def _expected(allowed: frozenset[str], caller: str) -> int | None:
    """The status the guard must answer with, or None when the caller is let through."""
    if allowed is PUBLIC:
        return None
    if caller == "anonymous":
        return 401
    if allowed is ADMIN:
        return None if caller == "admin" else 401
    if caller == "admin":
        return 401
    return None if caller in allowed else 403


async def test_the_access_table_lists_exactly_the_apis_routes(api: Api) -> None:
    schema = api.app.openapi()
    routes = {(method.upper(), path) for path, ops in schema["paths"].items() for method in ops}
    assert routes == set(ACCESS), {
        "routes with no entry": sorted(routes - set(ACCESS)),
        "entries with no route": sorted(set(ACCESS) - routes),
    }


async def test_every_route_admits_exactly_the_roles_the_rbac_matrix_names(api: Api) -> None:
    await api.onboard()
    tokens = {
        "anonymous": None,
        "admin": await api.admin_token(),
        "director": api.sis.director_token(),
        "instructor": api.sis.instructor_token("I1"),
        "student": api.sis.student_token(1),
    }
    wrong: list[str] = []
    for (method, path), allowed in sorted(ACCESS.items()):
        concrete = _concrete(path)
        for caller, token in tokens.items():
            headers = bearer(token) if token else {}
            response = await api.client.request(method, concrete, headers=headers)
            want = _expected(allowed, caller)
            got = response.status_code
            if got >= 500:
                wrong.append(f"{caller} {method} {path}: {got} (server error)")
            elif want is None and got in (401, 403):
                wrong.append(f"{caller} {method} {path}: refused with {got}, the matrix allows it")
            elif want is not None and got != want:
                wrong.append(f"{caller} {method} {path}: {got}, expected {want}")
            elif want == 403 and response.json()["error"]["code"] != REFUSAL_CODE.get(
                (method, path), "forbidden"
            ):
                wrong.append(f"{caller} {method} {path}: 403 with code {response.json()}")
    assert wrong == [], "\n".join(wrong)


# --- one university can reach none of another's records ---------------------------------------

TINY_JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")


@pytest.fixture
async def two_universities(fake_sis: FakeSIS) -> AsyncIterator[tuple[Api, dict[str, str], str]]:
    """University U1 with real records; University U2 onboarded, with its director's token."""
    async for context in build_api(make_settings(), fake_sis, now=DURING_CLASS):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        instructor = bearer(context.sis.instructor_token("I1"))
        director = bearer(context.sis.director_token())

        async with context.app.state.db.sessionmaker() as session:
            course = await session.scalar(select(Course).where(Course.course_code == "CSIS222"))
            assert course is not None
            sections = list(
                await session.scalars(
                    select(CourseSection).where(CourseSection.course_id == course.id)
                )
            )
            student = await session.scalar(select(Student).where(Student.student_number == "S001"))
            assert student is not None
            ids = {
                "course": str(course.id),
                "section": str(sections[0].id),
                "semester": str(sections[0].semester_id),
                "student": str(student.id),
            }

        # Thresholds low, so Finalize writes a warning letter into the notification log.
        await context.client.put(
            f"/api/courses/{ids['course']}/automation-config",
            json={"warning_threshold": 1, "drop_threshold": 5, "re_ask_interval": 1},
            headers=director,
        )
        current = (await context.client.get("/api/attendance/current", headers=instructor)).json()
        started = await context.client.post(
            "/api/attendance/sessions",
            json={"session_key": current["session"]["key"]},
            headers=instructor,
        )
        ids["session"] = started.json()["session"]["id"]
        finalized = await context.client.post(
            f"/api/attendance/sessions/{ids['session']}/finalize", headers=instructor
        )
        assert finalized.status_code == 200, finalized.text

        extra = await context.client.post(
            "/api/adhoc-sessions",
            json={
                "section_id": ids["section"],
                "date": (DURING_CLASS + timedelta(days=1)).date().isoformat(),
                "start_time": "14:00",
                "end_time": "15:00",
            },
            headers=instructor,
        )
        assert extra.status_code == 201, extra.text
        ids["adhoc"] = extra.json()["id"]

        exam = await context.client.post(
            "/api/exams",
            json={"section_ids": [str(s.id) for s in sections], "duration_minutes": 60},
            headers=instructor,
        )
        assert exam.status_code == 201, exam.text
        ids["exam"] = exam.json()["exam"]["id"]
        code = await context.client.post(
            f"/api/exams/{ids['exam']}/camera-codes", json={"label": "Back"}, headers=instructor
        )
        assert code.status_code == 201, code.text

        async with context.app.state.db.sessionmaker() as session:
            event = ProctoringEvent(
                exam_session_id=uuid.UUID(ids["exam"]),
                student_id=uuid.UUID(ids["student"]),
                camera_id="front",
                event_type=ProctoringEventType.PHONE_DETECTED,
                confidence=0.82,
                timestamp=DURING_CLASS + timedelta(minutes=5),
                details={"held_seconds": 4.0},
            )
            prompt = DropDecisionPrompt(
                student_id=uuid.UUID(ids["student"]),
                course_id=uuid.UUID(ids["course"]),
                section_id=uuid.UUID(ids["section"]),
                semester_id=uuid.UUID(ids["semester"]),
                absence_count=5,
                status=DropPromptStatus.PENDING,
            )
            session.add_all(
                [event, prompt, University(sis_university_id="U2", timezone="Asia/Beirut")]
            )
            await session.commit()
            ids["event"] = str(event.id)
            ids["prompt"] = str(prompt.id)

        other = context.sis.token("USR-DIR-U2", "director", university_id="U2")
        yield context, ids, other


def _by_id_calls(ids: dict[str, str]) -> list[tuple[str, str, dict]]:
    """Every route that takes one of University U1's ids, with a body it would accept."""
    filters = f"semester_id={ids['semester']}&course_id={ids['course']}"
    s, st, e, ev = ids["session"], ids["student"], ids["exam"], ids["event"]
    return [
        ("GET", f"/api/attendance/sessions/{s}", {}),
        ("POST", f"/api/attendance/sessions/{s}/end", {}),
        ("POST", f"/api/attendance/sessions/{s}/finalize", {}),
        ("PATCH", f"/api/attendance/sessions/{s}/records/{st}", {"json": {"status": "present"}}),
        (
            "POST",
            f"/api/attendance/sessions/{s}/suggestions/{st}",
            {"json": {"decision": "reject"}},
        ),
        ("POST", f"/api/attendance/sessions/{s}/records/{st}/confirm", {}),
        ("DELETE", f"/api/adhoc-sessions/{ids['adhoc']}", {}),
        (
            "POST",
            f"/api/students/{st}/face-enrollment",
            {"files": [("photos", ("a.jpg", TINY_JPEG, "image/jpeg"))] * 3},
        ),
        (
            "POST",
            f"/api/students/{st}/face-enrollment/verify",
            {"files": [("photo", ("a.jpg", TINY_JPEG, "image/jpeg"))]},
        ),
        ("DELETE", f"/api/students/{st}/face-enrollment", {}),
        ("GET", f"/api/courses/{ids['course']}/automation-config", {}),
        (
            "PUT",
            f"/api/courses/{ids['course']}/automation-config",
            {"json": {"warning_threshold": 9, "drop_threshold": 9, "re_ask_interval": 9}},
        ),
        ("POST", f"/api/drop-prompts/{ids['prompt']}/decision", {"json": {"decision": "no"}}),
        ("GET", f"/api/exams/{e}", {}),
        ("POST", f"/api/exams/{e}/close-grace", {}),
        ("POST", f"/api/exams/{e}/end", {}),
        ("GET", f"/api/exams/{e}/events", {}),
        ("PATCH", f"/api/exams/{e}/events/{ev}", {"json": {"review_status": "dismissed"}}),
        ("POST", f"/api/exams/{e}/camera-codes", {"json": {"label": "Side"}}),
        ("GET", f"/api/exams/{e}/camera-codes", {}),
        ("POST", f"/api/exams/{e}/flags", {"json": {"note": "look"}}),
        ("GET", f"/api/exams/{e}/events/{ev}/clip", {}),
        ("GET", f"/api/exams/{e}/events/{ev}/clip/stream", {}),
        ("GET", f"/api/reports/students/{st}?{filters}", {}),
        ("GET", f"/api/reports/exams/{e}/students", {}),
        ("GET", f"/api/reports/sessions/{s}/students", {}),
        ("GET", f"/api/reports/exams/{e}/export?format=csv", {}),
        ("GET", f"/api/reports/sessions/{s}/export?format=csv", {}),
        ("GET", f"/api/reports/exams/{e}", {}),
        ("GET", f"/api/reports/overview?{filters}", {}),
        ("GET", f"/api/reports/matrix?{filters}", {}),
        ("GET", f"/api/reports/students?{filters}", {}),
        ("GET", f"/api/reports/history/course?{filters}", {}),
    ]


async def test_another_universitys_director_reaches_none_of_these_records(
    two_universities: tuple[Api, dict[str, str], str],
) -> None:
    api, ids, other = two_universities
    leaks: list[str] = []
    for method, path, kwargs in _by_id_calls(ids):
        response = await api.client.request(method, path, headers=bearer(other), **kwargs)
        if response.status_code != 404:
            leaks.append(
                f"{method} {path.split('?')[0]}: {response.status_code} {response.text[:120]}"
            )
    assert leaks == [], "\n".join(leaks)


async def test_the_owning_universitys_director_does_reach_them(
    two_universities: tuple[Api, dict[str, str], str],
) -> None:
    """The control: the same reads succeed for University U1, so the 404s above are scoping."""
    api, ids, _other = two_universities
    director = bearer(api.sis.director_token())
    filters = f"semester_id={ids['semester']}&course_id={ids['course']}"
    for path in (
        f"/api/attendance/sessions/{ids['session']}",
        f"/api/courses/{ids['course']}/automation-config",
        f"/api/exams/{ids['exam']}",
        f"/api/exams/{ids['exam']}/events",
        f"/api/exams/{ids['exam']}/camera-codes",
        f"/api/reports/students/{ids['student']}?{filters}",
        f"/api/reports/exams/{ids['exam']}/students",
        f"/api/reports/sessions/{ids['session']}/students",
    ):
        response = await api.client.get(path, headers=director)
        assert response.status_code == 200, (path, response.text[:200])


async def test_another_universitys_lists_show_none_of_these_records(
    two_universities: tuple[Api, dict[str, str], str],
) -> None:
    api, ids, other = two_universities
    secrets = {name: value for name, value in ids.items() if name != "semester"}
    for path in (
        "/api/sections",
        "/api/students",
        "/api/dashboard/today",
        "/api/adhoc-sessions",
        "/api/attendance/pending-finalization",
        "/api/drop-prompts",
        "/api/notifications",
        "/api/exams",
        "/api/exams/awaiting-review",
        "/api/reports/history",
        "/api/reports/daily",
    ):
        response = await api.client.get(path, headers=bearer(other))
        assert response.status_code in (200, 404, 422), (path, response.status_code)
        found = [name for name, value in secrets.items() if value in response.text]
        assert found == [], (path, found)
