"""The Attendance Matrix tab: students down, sessions across."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.services.principal import Principal
from app.features.reporting.workspace.repositories import (
    attendance_repository,
    audit_repository,
    roster_repository,
)
from app.features.reporting.workspace.services import table_paging
from app.features.reporting.workspace.services.report_filters import ReportFilters, resolve_scope
from app.features.reporting.workspace.services.report_rows import (
    MatrixRow,
    SessionColumn,
    Thresholds,
)
from app.features.reporting.workspace.services.row_builders import (
    record_actors,
    record_cell,
    session_column,
)
from app.features.reporting.workspace.services.students_service import (
    STUDENT_SORT_KEYS,
    filter_students,
    student_rows,
)
from app.features.reporting.workspace.services.table_paging import TablePage, TableQuery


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
    roster = await roster_repository.roster(session, scope)
    rows, limits = await student_rows(session, scope, roster)
    page = table_paging.apply(
        filter_students(rows, status=status, enrollment=enrollment),
        query,
        sort_keys=STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    sessions = await attendance_repository.sessions_in_scope(session, scope)
    columns = [session_column(attendance, scope) for attendance in sessions]
    records = await attendance_repository.attendance_records(
        session, [c.session_id for c in columns], [row.student_id for row in page.rows]
    )
    names = await audit_repository.actor_names(
        session, scope.course.university_id, record_actors(list(records.values()))
    )
    matrix = [
        MatrixRow(
            student=row,
            cells=[
                record_cell(records.get((row.student_id, c.session_id)), names) for c in columns
            ],
            in_session=[row.section_id in c.section_ids for c in columns],
        )
        for row in page.rows
    ]
    return (
        columns,
        TablePage(rows=matrix, total=page.total, page=page.page, page_size=page.page_size),
        limits,
    )
