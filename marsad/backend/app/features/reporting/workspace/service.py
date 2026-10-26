"""The report workspace (spec §4.7 D, extended): Overview, Attendance Matrix, Students, Exams and
Sessions for one Semester → Course, optionally one section and a date range.

The rules the four original reports follow hold here too (see `features/reporting/service.py`):

* **Pulled, never pushed, and read-only.** Nothing here writes, sends or queues.
* **A live query, never a document.** No table, no cache, no stored totals.
* **One count.** A student's absences are `absence_automation.final_absence_counts`, the number
  §4.6 acted on, course-wide (D-REP-6); the rate's denominator is their own settled records
  (D-REP-3). Those totals are for the semester; the date range narrows which sessions and exams
  a view lists, never the official count.
* **Only final records count.** Draft sessions appear in the matrix and the sessions list, marked
  as drafts, and contribute nothing to a total.
* **Scope is server-side**: `resolve_scope` for course views, Phase 8's `load_for` for an exam,
  and the visible sections for a session. Students are refused by the route guard.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceReviewStatus,
    AttendanceSessionStatus,
    AttendanceStatus,
    DropPromptStatus,
    PreAttendanceStatus,
    ProctoringReviewStatus,
)
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.features.absence_automation import state_machine as absence_automation
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.proctoring import service as exam_service
from app.features.proctoring.models import ExamSession, ProctoringEvent
from app.features.reporting.scope import _settled_occasions_by_student, _visible_section_ids
from app.features.reporting.workspace import queries, tables
from app.features.reporting.workspace.filters import ReportFilters, ReportScope, resolve_scope
from app.features.reporting.workspace.rows import (
    Cell,
    EventEntry,
    ExamHistoryEntry,
    ExamRow,
    ExamStudentRow,
    ExamStudents,
    MatrixRow,
    NotificationEntry,
    OverrideEntry,
    Overview,
    PromptEntry,
    SessionColumn,
    SessionRow,
    SessionStudentRow,
    StudentDetail,
    StudentRow,
    Thresholds,
    TimelineEntry,
    marker,
    rate,
    threshold_status,
)
from app.features.reporting.workspace.tables import TablePage, TableQuery

STUDENT_SORT_KEYS: dict[str, Any] = {
    "name": lambda r: r.name.casefold(),
    "student_number": lambda r: r.student_number,
    "section": lambda r: r.section_name,
    "enrollment_status": lambda r: r.enrollment_status,
    "sessions_attended": lambda r: r.sessions_attended,
    "absences": lambda r: r.absences,
    "attendance_rate": lambda r: r.attendance_rate,
    "threshold_status": lambda r: ("ok", "warning", "drop").index(r.threshold_status),
    "warning_sent_at": lambda r: r.warning_sent_at,
    "drop_prompt_status": lambda r: r.drop_prompt_status,
    "exam_absences": lambda r: r.exam_absences,
    "flags": lambda r: r.flags,
    "last_seen": lambda r: r.last_seen,
}
STATUS_FILTERS = {"ok", "warning", "drop", "at_risk"}


# -- students: the rows every course view is built on --------------------------------------------


async def _student_rows(
    session: AsyncSession, scope: ReportScope, roster: Sequence[queries.RosterEntry]
) -> tuple[list[StudentRow], Thresholds]:
    """Every figure the Students tab shows, for a whole roster in a fixed number of queries."""
    limits = await queries.thresholds(session, scope.course.id)
    ids = [entry.student.id for entry in roster]
    if not ids:
        return [], limits
    absences = await absence_automation.final_absence_counts(
        session, student_ids=ids, course_id=scope.course.id, semester_id=scope.semester.id
    )
    occasions = await _settled_occasions_by_student(
        session, student_ids=ids, course_id=scope.course.id, semester_id=scope.semester.id
    )
    attended = await queries.present_counts(session, scope, ids)
    seen = await queries.last_seen(session, scope, ids)
    states = await queries.automation_states(session, scope, ids)
    prompts = await queries.drop_prompts(session, scope, ids)
    missed_exams = await queries.exam_absence_counts(session, scope, ids)
    course_exams = await queries.exams_in_scope(session, scope, use_dates=False, course_wide=True)
    flags = await queries.flag_counts(session, [exam.id for exam in course_exams], ids)
    names = await queries.actor_names(
        session,
        scope.course.university_id,
        (prompt.decided_by for history in prompts.values() for prompt in history),
    )

    rows = []
    for entry in roster:
        student = entry.student
        count = absences[student.id]
        settled = occasions[student.id]
        history = prompts.get(student.id, [])
        latest = history[-1] if history else None
        state = states.get(student.id)
        flagged, unreviewed = flags.get(student.id, (0, 0))
        rows.append(
            StudentRow(
                student_id=student.id,
                student_number=student.student_number,
                name=student.name,
                section_id=entry.section.id,
                section_name=entry.section.section_name,
                enrollment_status=entry.enrollment_status.value,
                dropped_at=entry.dropped_at,
                sessions_attended=attended.get(student.id, 0),
                absences=count,
                occasions=settled,
                attendance_rate=rate(settled - count, settled),
                threshold_status=threshold_status(count, limits),
                warning_sent_at=state.warning_sent_at if state else None,
                drop_prompt_status=latest.status.value if latest else None,
                drop_prompt_raised_at=latest.created_at if latest else None,
                drop_decided_at=latest.decided_at if latest else None,
                drop_decided_by_name=(
                    names.get(latest.decided_by) if latest and latest.decided_by else None
                ),
                drop_prompts=len(history),
                exam_absences=missed_exams.get(student.id, 0),
                flags=flagged,
                flags_unreviewed=unreviewed,
                last_seen=seen.get(student.id),
            )
        )
    return rows, limits


def _filter_students(
    rows: list[StudentRow], *, status: str | None, enrollment: str | None
) -> list[StudentRow]:
    if status == "at_risk":
        rows = [row for row in rows if row.threshold_status != "ok"]
    elif status in STATUS_FILTERS:
        rows = [row for row in rows if row.threshold_status == status]
    if enrollment in ("enrolled", "dropped"):
        rows = [row for row in rows if row.enrollment_status == enrollment]
    return rows


async def students_table(
    session: AsyncSession,
    principal: Principal,
    filters: ReportFilters,
    query: TableQuery,
    *,
    status: str | None = None,
    enrollment: str | None = None,
) -> tuple[TablePage[StudentRow], Thresholds]:
    scope = await resolve_scope(session, principal, filters)
    roster = await queries.roster(session, scope)
    rows, limits = await _student_rows(session, scope, roster)
    page = tables.apply(
        _filter_students(rows, status=status, enrollment=enrollment),
        query,
        sort_keys=STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    return page, limits


# -- overview -----------------------------------------------------------------------------------


async def overview(session: AsyncSession, principal: Principal, filters: ReportFilters) -> Overview:
    scope = await resolve_scope(session, principal, filters)
    roster = await queries.roster(session, scope)
    rows, limits = await _student_rows(session, scope, roster)
    enrolled = [row for row in rows if row.enrollment_status == "enrolled"]

    sessions = await queries.sessions_in_scope(session, scope)
    finalized = [s.id for s in sessions if s.status is AttendanceSessionStatus.FINALIZED]
    tallies = await queries.session_tallies(session, finalized, scope.section_ids)
    present = sum(t.get(AttendanceStatus.PRESENT, 0) for t in tallies.values())
    settled = sum(sum(t.values()) for t in tallies.values())

    exams = await queries.exams_in_scope(session, scope)
    events = await queries.exam_events(
        session, [exam.id for exam in exams], student_ids=[row.student_id for row in rows]
    )
    prompts = await queries.prompt_tallies(session, scope)
    return Overview(
        students=len(enrolled),
        dropped_students=len(rows) - len(enrolled),
        sessions_finalized=len(finalized),
        sessions_unfinalized=len(sessions) - len(finalized),
        exams=len(exams),
        attendance_rate=rate(present, settled),
        records_settled=settled,
        at_or_above_warning=sum(1 for row in enrolled if row.absences >= limits.warning),
        at_or_above_drop=sum(1 for row in enrolled if row.absences >= limits.drop),
        pending_drop_decisions=prompts.get(DropPromptStatus.PENDING, 0),
        failed_drop_decisions=prompts.get(DropPromptStatus.SIS_FAILED, 0),
        events_awaiting_review=sum(
            1 for event in events if event.review_status is ProctoringReviewStatus.UNREVIEWED
        ),
        thresholds=limits,
    )


# -- the attendance matrix ----------------------------------------------------------------------


def _column(attendance: AttendanceSession, scope: ReportScope) -> SessionColumn:
    visible = [s for s in scope.sections if s.id in attendance.section_ids]
    return SessionColumn(
        session_id=attendance.id,
        session_date=attendance.session_date,
        start_time=attendance.start_time,
        end_time=attendance.end_time,
        status=attendance.status.value,
        finalized=attendance.status is AttendanceSessionStatus.FINALIZED,
        source=attendance.source.value,
        section_ids=[s.id for s in visible],
        section_names=[s.section_name for s in visible],
    )


def _cell(record: Attendance | None, names: dict[str, str]) -> Cell | None:
    if record is None:
        return None
    by, actor = marker(record.marked_by)
    return Cell(
        status=record.status,
        overridden=record.review_status is AttendanceReviewStatus.OVERRIDDEN,
        review_status=record.review_status.value,
        marked_by=by,
        marked_by_name=names.get(actor) if actor else None,
        confidence=record.confidence,
        timestamp=record.timestamp,
    )


def _actors(records: Sequence[Attendance]) -> list[str | None]:
    return [marker(record.marked_by)[1] for record in records]


async def attendance_matrix(
    session: AsyncSession,
    principal: Principal,
    filters: ReportFilters,
    query: TableQuery,
    *,
    status: str | None = None,
    enrollment: str | None = None,
) -> tuple[list[SessionColumn], TablePage[MatrixRow], Thresholds]:
    """Students down, sessions across in date order. Rows are paged on the server; cells are
    fetched only for the page's students, in one query."""
    scope = await resolve_scope(session, principal, filters)
    roster = await queries.roster(session, scope)
    rows, limits = await _student_rows(session, scope, roster)
    page = tables.apply(
        _filter_students(rows, status=status, enrollment=enrollment),
        query,
        sort_keys=STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    sessions = await queries.sessions_in_scope(session, scope)
    columns = [_column(attendance, scope) for attendance in sessions]
    records = await queries.attendance_records(
        session, [c.session_id for c in columns], [row.student_id for row in page.rows]
    )
    names = await queries.actor_names(
        session, scope.course.university_id, _actors(list(records.values()))
    )
    matrix = [
        MatrixRow(
            student=row,
            cells=[_cell(records.get((row.student_id, c.session_id)), names) for c in columns],
            in_session=[row.section_id in c.section_ids for c in columns],
        )
        for row in page.rows
    ]
    return (
        columns,
        TablePage(rows=matrix, total=page.total, page=page.page, page_size=page.page_size),
        limits,
    )


# -- one student ---------------------------------------------------------------------------------


def _event(event: ProctoringEvent, names: dict[str, str]) -> EventEntry:
    label = event.details.get("camera") if isinstance(event.details, dict) else None
    return EventEntry(
        id=event.id,
        event_type=event.event_type.value,
        timestamp=event.timestamp,
        ended_at=event.ended_at,
        confidence=event.confidence,
        review_status=event.review_status.value,
        camera_id=event.camera_id,
        camera_label=label if isinstance(label, str) else None,
        reviewed_by_name=names.get(event.reviewed_by) if event.reviewed_by else None,
        reviewed_at=event.reviewed_at,
    )


async def student_detail(
    session: AsyncSession, principal: Principal, filters: ReportFilters, student_id: uuid.UUID
) -> StudentDetail:
    """Everything this course holds about one student this semester: every session, the §4.6
    history (warning, prompts, decisions, every notice and whether it was really sent), each exam
    with its flags, and every manual action. 404 unless the student is in a section the caller
    can see."""
    scope = await resolve_scope(session, principal, filters)
    entry = next(
        (e for e in await queries.roster(session, scope) if e.student.id == student_id), None
    )
    if entry is None:
        raise APIError(404, "student_not_found", "No such student in this course")
    [row], limits = await _student_rows(session, scope, [entry])

    every_session = await queries.sessions_in_scope(session, scope, use_dates=False)
    theirs = [s for s in every_session if entry.section.id in s.section_ids]
    records = await queries.attendance_records(session, [s.id for s in theirs], [student_id])
    prompts = (await queries.drop_prompts(session, scope, [student_id])).get(student_id, [])
    state = (await queries.automation_states(session, scope, [student_id])).get(student_id)
    exams = await queries.exam_history(session, scope, student_id)
    events = await queries.exam_events(
        session,
        [exam.id for _, exam in exams],
        student_ids=[student_id],
        include_unattributed=False,
    )
    overrides = await queries.overrides_for(
        session,
        student_id,
        session_ids=[s.id for s in theirs],
        prompt_ids=[p.id for p in prompts],
    )
    notices = await queries.notifications_for(session, scope, student_id)
    names = await queries.actor_names(
        session,
        scope.course.university_id,
        [
            *_actors(list(records.values())),
            *(p.decided_by for p in prompts),
            *(e.reviewed_by for e in events),
            *(o.performed_by for o in overrides),
        ],
    )

    by_exam: dict[uuid.UUID, list[EventEntry]] = {}
    for event in events:
        by_exam.setdefault(event.exam_session_id, []).append(_event(event, names))
    # The timeline lists every session of the student's section, not just the visible slice
    # of the filter: a student's own history is read whole.
    full_scope = ReportScope(
        course=scope.course,
        semester=scope.semester,
        sections=[entry.section],
        course_section_ids=scope.course_section_ids,
        date_from=None,
        date_to=None,
        timezone=scope.timezone,
    )
    return StudentDetail(
        student=row,
        thresholds=limits,
        count_at_last_no=state.count_at_last_no if state else None,
        timeline=[
            TimelineEntry(
                session=_column(s, full_scope),
                cell=_cell(records.get((student_id, s.id)), names),
            )
            for s in theirs
        ],
        prompts=[
            PromptEntry(
                id=p.id,
                status=p.status.value,
                absence_count=p.absence_count,
                created_at=p.created_at,
                decided_at=p.decided_at,
                decided_by_name=names.get(p.decided_by) if p.decided_by else None,
                reason=p.reason,
                last_error=p.last_error,
            )
            for p in prompts
        ],
        notifications=[
            NotificationEntry(
                id=n.id,
                type=n.type.value,
                channel=n.channel.value,
                status=n.status.value,
                recipient_type=n.recipient_type.value,
                created_at=n.created_at,
                sent_at=n.sent_at,
                error=n.error,
            )
            for n in notices
        ],
        exams=[
            ExamHistoryEntry(
                exam_id=exam.id,
                start_time=exam.start_time,
                exam_status=exam.status.value,
                result=result.status.value,
                first_detected_at=result.first_detected_at,
                confidence=result.confidence,
                events=by_exam.get(exam.id, []),
            )
            for result, exam in exams
        ],
        overrides=[
            OverrideEntry(
                id=o.id,
                action_type=o.action_type,
                timestamp=o.timestamp,
                performed_by_name=names.get(o.performed_by),
                performed_by_role=o.performed_by_role,
                reason=o.reason,
                session_id=_uuid_or_none(o.details.get("session_id")),
                previous=_str_or_none(o.details.get("from")),
                new=_str_or_none(o.details.get("to")),
            )
            for o in overrides
        ],
    )


def _uuid_or_none(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def _str_or_none(value: object) -> str | None:
    return str(value) if value is not None else None


# -- exams --------------------------------------------------------------------------------------

EXAM_SORT_KEYS: dict[str, Any] = {
    "start_time": lambda r: r.start_time,
    "status": lambda r: r.status,
    "roster": lambda r: r.roster,
    "present": lambda r: r.present,
    "absent": lambda r: r.absent,
    "flagged_students": lambda r: r.flagged_students,
    "events_unreviewed": lambda r: r.events_unreviewed,
}


def _exam_row(
    exam: ExamSession,
    section_names: list[str],
    tally: dict[PreAttendanceStatus, int],
    events: Sequence[ProctoringEvent],
) -> ExamRow:
    return ExamRow(
        exam_id=exam.id,
        start_time=exam.start_time,
        scheduled_end=exam.scheduled_end,
        ended_at=exam.ended_at,
        status=exam.status.value,
        section_names=section_names,
        roster=sum(tally.values()),
        present=tally.get(PreAttendanceStatus.PRESENT, 0),
        absent=tally.get(PreAttendanceStatus.ABSENT, 0),
        pending=tally.get(PreAttendanceStatus.PENDING, 0),
        flagged_students=len({e.student_id for e in events if e.student_id is not None}),
        events=len(events),
        events_unreviewed=sum(
            1 for e in events if e.review_status is ProctoringReviewStatus.UNREVIEWED
        ),
        provisional=exam.ended_at is None,
    )


async def exam_list(
    session: AsyncSession, principal: Principal, filters: ReportFilters, query: TableQuery
) -> TablePage[ExamRow]:
    scope = await resolve_scope(session, principal, filters)
    exams = await queries.exams_in_scope(session, scope)
    exam_ids = [exam.id for exam in exams]
    tallies = await queries.exam_tallies(session, exam_ids, scope.section_ids)
    roster_ids = [e.student.id for e in await queries.roster(session, scope)]
    events = await queries.exam_events(session, exam_ids, student_ids=roster_ids)
    by_exam: dict[uuid.UUID, list[ProctoringEvent]] = {}
    for event in events:
        by_exam.setdefault(event.exam_session_id, []).append(event)
    rows = [
        _exam_row(
            exam,
            [s.section_name for s in scope.sections if s.id in exam.course_section_ids],
            tallies.get(exam.id, {}),
            by_exam.get(exam.id, []),
        )
        for exam in exams
    ]
    return tables.apply(
        rows,
        query
        if query.sort
        else TableQuery(query.page, query.page_size, "start_time", True, query.search),
        sort_keys=EXAM_SORT_KEYS,
        default_sort="start_time",
        search_text=lambda row: row.search_text,
    )


EXAM_STUDENT_SORT_KEYS: dict[str, Any] = {
    "name": lambda r: r.name.casefold(),
    "student_number": lambda r: r.student_number,
    "section": lambda r: r.section_name,
    "result": lambda r: r.result,
    "arrival": lambda r: r.arrival,
    "confidence": lambda r: r.confidence,
    "flag_count": lambda r: r.flag_count,
    "unreviewed": lambda r: r.unreviewed,
}


async def exam_students(
    session: AsyncSession,
    principal: Principal,
    exam_id: uuid.UUID,
    query: TableQuery,
    *,
    group: str = "all",
    section_id: uuid.UUID | None = None,
) -> tuple[ExamStudents, TablePage[ExamStudentRow]]:
    """The post-exam report as one table, a row per student (spec §4.7 A's three lists are its
    three groups). Phase 8's own access check decides who may open it, and rows are limited to
    the caller's visible sections."""
    exam = await exam_service.load_for(session, principal, exam_id)
    visible = set((await session.scalars(_visible_section_ids(principal))).all()).intersection(
        exam.course_section_ids
    )
    if section_id is not None:
        if section_id not in visible:
            raise APIError(404, "section_not_found", "No such section")
        visible = {section_id}
    results = await queries.exam_results(session, exam, visible)
    events = await queries.exam_events(
        session, [exam.id], student_ids=[student.id for _, student, _ in results]
    )
    names = await queries.actor_names(
        session, principal.university.id, (e.reviewed_by for e in events)
    )
    by_student: dict[uuid.UUID | None, list[ProctoringEvent]] = {}
    for event in events:
        by_student.setdefault(event.student_id, []).append(event)

    rows = []
    for result, student, section in results:
        mine = by_student.get(student.id, [])
        rows.append(
            ExamStudentRow(
                student_id=student.id,
                student_number=student.student_number,
                name=student.name,
                section_name=section.section_name,
                result=result.status.value,
                arrival=result.first_detected_at,
                confidence=result.confidence,
                seat_zone=None,
                cameras=sorted({_event(e, names).camera_label or e.camera_id for e in mine}),
                flag_count=len(mine),
                flag_types=sorted({e.event_type.value for e in mine}),
                unreviewed=_reviewed(mine, ProctoringReviewStatus.UNREVIEWED),
                confirmed=_reviewed(mine, ProctoringReviewStatus.CONFIRMED),
                dismissed=_reviewed(mine, ProctoringReviewStatus.DISMISSED),
                events=[_event(e, names) for e in mine],
            )
        )
    groups = {
        "all": len(rows),
        "present": sum(1 for r in rows if r.result == "present"),
        "absent": sum(1 for r in rows if r.result == "absent"),
        "flagged": sum(1 for r in rows if r.flag_count),
    }
    chosen = {
        "present": [r for r in rows if r.result == "present"],
        "absent": [r for r in rows if r.result == "absent"],
        "flagged": [r for r in rows if r.flag_count],
    }.get(group, rows)
    tally: dict[PreAttendanceStatus, int] = {}
    for result, _, _ in results:
        tally[result.status] = tally.get(result.status, 0) + 1
    names_of_sections = sorted({section.section_name for _, _, section in results})
    header = ExamStudents(
        exam=_exam_row(exam, names_of_sections, tally, events),
        groups=groups,
        unattributed=[_event(e, names) for e in by_student.get(None, [])],
    )
    page = tables.apply(
        chosen,
        query,
        sort_keys=EXAM_STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    return header, page


def _reviewed(events: Sequence[ProctoringEvent], status: ProctoringReviewStatus) -> int:
    return sum(1 for event in events if event.review_status is status)


# -- sessions -----------------------------------------------------------------------------------

SESSION_SORT_KEYS: dict[str, Any] = {
    "start_time": lambda r: r.session.start_time,
    "status": lambda r: r.session.status,
    "source": lambda r: r.session.source,
    "present": lambda r: r.present,
    "absent": lambda r: r.absent,
    "finalized_at": lambda r: r.finalized_at,
}


async def session_list(
    session: AsyncSession,
    principal: Principal,
    filters: ReportFilters,
    query: TableQuery,
    *,
    status: str | None = None,
) -> TablePage[SessionRow]:
    scope = await resolve_scope(session, principal, filters)
    sessions = await queries.sessions_in_scope(session, scope)
    if status in {s.value for s in AttendanceSessionStatus}:
        sessions = [s for s in sessions if s.status.value == status]
    tallies = await queries.session_tallies(session, [s.id for s in sessions], scope.section_ids)
    names = await queries.actor_names(
        session,
        scope.course.university_id,
        [*(s.started_by for s in sessions), *(s.finalized_by for s in sessions)],
    )
    rows = [
        SessionRow(
            session=_column(s, scope),
            present=tallies.get(s.id, {}).get(AttendanceStatus.PRESENT, 0),
            absent=tallies.get(s.id, {}).get(AttendanceStatus.ABSENT, 0),
            started_by_name=names.get(s.started_by),
            finalized_at=s.finalized_at,
            finalized_by_name=names.get(s.finalized_by) if s.finalized_by else None,
        )
        for s in sessions
    ]
    return tables.apply(
        rows,
        query
        if query.sort
        else TableQuery(query.page, query.page_size, "start_time", True, query.search),
        sort_keys=SESSION_SORT_KEYS,
        default_sort="start_time",
        search_text=lambda row: row.search_text,
    )


SESSION_STUDENT_SORT_KEYS: dict[str, Any] = {
    "name": lambda r: r.name.casefold(),
    "student_number": lambda r: r.student_number,
    "section": lambda r: r.section_name,
    "status": lambda r: r.cell.status.value if r.cell else None,
    "timestamp": lambda r: r.cell.timestamp if r.cell else None,
    "confidence": lambda r: r.cell.confidence if r.cell else None,
}


async def session_students(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID, query: TableQuery
) -> tuple[SessionRow, TablePage[SessionStudentRow]]:
    """One attendance session in full, a row per student of the caller's sections in it. 404
    for a session in another university or covering none of the caller's sections."""
    attendance = await session.get(AttendanceSession, session_id)
    visible = set((await session.scalars(_visible_section_ids(principal))).all())
    if (
        attendance is None
        or attendance.university_id != principal.university.id
        or not visible.intersection(attendance.section_ids)
    ):
        raise APIError(404, "session_not_found", "No such attendance session")
    sections = list(visible.intersection(attendance.section_ids))
    people = await queries.session_roster(session, attendance, sections)
    records = await queries.attendance_records(session, [attendance.id], [s.id for s, _ in people])
    names = await queries.actor_names(
        session,
        principal.university.id,
        [
            attendance.started_by,
            attendance.finalized_by,
            *_actors(list(records.values())),
        ],
    )
    tally: dict[AttendanceStatus, int] = {}
    for record in records.values():
        tally[record.status] = tally.get(record.status, 0) + 1
    section_names = {section.id: section.section_name for _, section in people}
    header = SessionRow(
        session=SessionColumn(
            session_id=attendance.id,
            session_date=attendance.session_date,
            start_time=attendance.start_time,
            end_time=attendance.end_time,
            status=attendance.status.value,
            finalized=attendance.status is AttendanceSessionStatus.FINALIZED,
            source=attendance.source.value,
            section_ids=sections,
            section_names=sorted(set(section_names.values())),
        ),
        present=tally.get(AttendanceStatus.PRESENT, 0),
        absent=tally.get(AttendanceStatus.ABSENT, 0),
        started_by_name=names.get(attendance.started_by),
        finalized_at=attendance.finalized_at,
        finalized_by_name=names.get(attendance.finalized_by) if attendance.finalized_by else None,
    )
    rows = [
        SessionStudentRow(
            student_id=student.id,
            student_number=student.student_number,
            name=student.name,
            section_name=section.section_name,
            cell=_cell(records.get((student.id, attendance.id)), names),
        )
        for student, section in people
    ]
    page = tables.apply(
        rows,
        query,
        sort_keys=SESSION_STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    return header, page
