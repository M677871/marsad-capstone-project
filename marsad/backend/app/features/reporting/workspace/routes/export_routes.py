"""The workspace's exports: the same views, through the same checks, without paging.

A file holds what the caller has on screen (the same filters, sort and visible columns), with
nothing a view would not show them.
"""

import uuid
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import DBSession, TeachingUser
from app.core.identity.services.principal import Principal
from app.features.reporting.workspace.dependencies import Enrollment, Filters, StudentStatus, Table
from app.features.reporting.workspace.services import export_service as export
from app.features.reporting.workspace.services import workspace_service as service
from app.features.reporting.workspace.services.report_filters import ReportFilters, resolve_scope
from app.features.reporting.workspace.services.table_paging import TableQuery

router = APIRouter(prefix="/reports", tags=["reports"])

FileFormat = Literal["csv", "xlsx"]
#: Comma-separated column keys: the columns the caller has visible, so a file matches the screen.
Columns = Annotated[str | None, Query(max_length=2000)]


FILE_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "The file",
        "content": {export.CSV_MEDIA_TYPE: {}, export.XLSX_MEDIA_TYPE: {}},
    }
}


def _everything(query: TableQuery) -> TableQuery:
    """The same view without paging: what an export contains."""
    return TableQuery(1, None, query.sort, query.descending, query.search)


def _keys(columns: str | None) -> list[str] | None:
    return [key.strip() for key in columns.split(",") if key.strip()] if columns else None


def _file(content: bytes, media_type: str, name: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            # A report names people: never leave a copy in a shared cache.
            "Cache-Control": "no-store",
        },
    )


def _formatter(principal: Principal) -> export.Formatter:
    return export.Formatter(ZoneInfo(principal.university.timezone))


# -- exports: the same views, through the same checks, without paging ----------------------------


@router.get("/export/students", response_class=Response, responses=FILE_RESPONSE)
async def export_students(
    principal: TeachingUser,
    session: DBSession,
    filters: Filters,
    table: Table,
    file_format: Annotated[FileFormat, Query(alias="format")] = "csv",
    columns: Columns = None,
    status: Annotated[StudentStatus | None, Query()] = None,
    enrollment: Annotated[Enrollment | None, Query()] = None,
) -> Response:
    page, _ = await service.students_table(
        session, principal, filters, _everything(table), status=status, enrollment=enrollment
    )
    chosen = export.choose(export.student_columns(_formatter(principal)), _keys(columns))
    content, media = export.render(file_format, "Students", chosen, page.rows)
    return _file(content, media, await _name(session, principal, filters, "students", file_format))


@router.get("/export/matrix", response_class=Response, responses=FILE_RESPONSE)
async def export_matrix(
    principal: TeachingUser,
    session: DBSession,
    filters: Filters,
    table: Table,
    file_format: Annotated[FileFormat, Query(alias="format")] = "csv",
    columns: Columns = None,
    status: Annotated[StudentStatus | None, Query()] = None,
    enrollment: Annotated[Enrollment | None, Query()] = None,
) -> Response:
    sessions, page, _ = await service.attendance_matrix(
        session, principal, filters, _everything(table), status=status, enrollment=enrollment
    )
    chosen = export.choose(export.matrix_columns(_formatter(principal), sessions), _keys(columns))
    content, media = export.render(file_format, "Attendance matrix", chosen, page.rows)
    return _file(content, media, await _name(session, principal, filters, "matrix", file_format))


@router.get("/export/sessions", response_class=Response, responses=FILE_RESPONSE)
async def export_sessions(
    principal: TeachingUser,
    session: DBSession,
    filters: Filters,
    table: Table,
    file_format: Annotated[FileFormat, Query(alias="format")] = "csv",
    columns: Columns = None,
    status: Annotated[Literal["active", "ended", "finalized"] | None, Query()] = None,
) -> Response:
    page = await service.session_list(
        session, principal, filters, _everything(table), status=status
    )
    chosen = export.choose(export.session_columns(_formatter(principal)), _keys(columns))
    content, media = export.render(file_format, "Sessions", chosen, page.rows)
    return _file(content, media, await _name(session, principal, filters, "sessions", file_format))


@router.get("/export/exams", response_class=Response, responses=FILE_RESPONSE)
async def export_exams(
    principal: TeachingUser,
    session: DBSession,
    filters: Filters,
    table: Table,
    file_format: Annotated[FileFormat, Query(alias="format")] = "csv",
    columns: Columns = None,
) -> Response:
    page = await service.exam_list(session, principal, filters, _everything(table))
    chosen = export.choose(export.exam_columns(_formatter(principal)), _keys(columns))
    content, media = export.render(file_format, "Exams", chosen, page.rows)
    return _file(content, media, await _name(session, principal, filters, "exams", file_format))


@router.get("/exams/{exam_id}/export", response_class=Response, responses=FILE_RESPONSE)
async def export_exam_students(
    exam_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    table: Table,
    file_format: Annotated[FileFormat, Query(alias="format")] = "csv",
    columns: Columns = None,
    group: Annotated[Literal["all", "present", "absent", "flagged"], Query()] = "all",
    section_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Response:
    header, page = await service.exam_students(
        session, principal, exam_id, _everything(table), group=group, section_id=section_id
    )
    chosen = export.choose(export.exam_student_columns(_formatter(principal)), _keys(columns))
    content, media = export.render(file_format, "Exam report", chosen, page.rows)
    stamp = header.exam.start_time.astimezone(_formatter(principal).timezone).strftime("%Y-%m-%d")
    name = export.filename("exam", stamp, group, file_format=file_format)
    return _file(content, media, name)


@router.get("/sessions/{session_id}/export", response_class=Response, responses=FILE_RESPONSE)
async def export_session_students(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    table: Table,
    file_format: Annotated[FileFormat, Query(alias="format")] = "csv",
    columns: Columns = None,
) -> Response:
    header, page = await service.session_students(
        session, principal, session_id, _everything(table)
    )
    chosen = export.choose(export.session_student_columns(_formatter(principal)), _keys(columns))
    content, media = export.render(file_format, "Session", chosen, page.rows)
    name = export.filename(
        "session", header.session.session_date.isoformat(), file_format=file_format
    )
    return _file(content, media, name)


async def _name(
    session: AsyncSession, principal: Principal, filters: ReportFilters, view: str, file_format: str
) -> str:
    scope = await resolve_scope(session, principal, filters)
    return export.filename(
        view, scope.course.course_code, scope.semester.name, file_format=file_format
    )
