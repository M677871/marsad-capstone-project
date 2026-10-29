"""The Sessions tab, and one attendance session as a table."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AttendanceSessionStatus, AttendanceStatus
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.reporting.workspace.repositories import (
    attendance_repository,
    audit_repository,
    roster_repository,
    section_repository,
)
from app.features.reporting.workspace.services import table_paging
from app.features.reporting.workspace.services.report_filters import ReportFilters, resolve_scope
from app.features.reporting.workspace.services.report_rows import (
    SessionColumn,
    SessionRow,
    SessionStudentRow,
)
from app.features.reporting.workspace.services.row_builders import (
    record_actors,
    record_cell,
    session_column,
)
from app.features.reporting.workspace.services.table_paging import TablePage, TableQuery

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
    sessions = await attendance_repository.sessions_in_scope(session, scope)
    if status in {s.value for s in AttendanceSessionStatus}:
        sessions = [s for s in sessions if s.status.value == status]
    tallies = await attendance_repository.session_tallies(
        session, [s.id for s in sessions], scope.section_ids
    )
    names = await audit_repository.actor_names(
        session,
        scope.course.university_id,
        [*(s.started_by for s in sessions), *(s.finalized_by for s in sessions)],
    )
    rows = [
        SessionRow(
            session=session_column(s, scope),
            present=tallies.get(s.id, {}).get(AttendanceStatus.PRESENT, 0),
            absent=tallies.get(s.id, {}).get(AttendanceStatus.ABSENT, 0),
            started_by_name=names.get(s.started_by),
            finalized_at=s.finalized_at,
            finalized_by_name=names.get(s.finalized_by) if s.finalized_by else None,
        )
        for s in sessions
    ]
    return table_paging.apply(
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
    attendance = await attendance_repository.attendance_session(session, session_id)
    visible = await section_repository.visible_section_id_set(session, principal)
    if (
        attendance is None
        or attendance.university_id != principal.university.id
        or not visible.intersection(attendance.section_ids)
    ):
        raise APIError(404, "session_not_found", "No such attendance session")
    sections = list(visible.intersection(attendance.section_ids))
    people = await roster_repository.session_roster(session, attendance, sections)
    records = await attendance_repository.attendance_records(
        session, [attendance.id], [s.id for s, _ in people]
    )
    names = await audit_repository.actor_names(
        session,
        principal.university.id,
        [
            attendance.started_by,
            attendance.finalized_by,
            *record_actors(list(records.values())),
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
            cell=record_cell(records.get((student.id, attendance.id)), names),
        )
        for student, section in people
    ]
    page = table_paging.apply(
        rows,
        query,
        sort_keys=SESSION_STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    return header, page
