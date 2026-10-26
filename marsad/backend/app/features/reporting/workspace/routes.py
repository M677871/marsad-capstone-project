"""The report workspace over HTTP: every route is a GET that changes nothing (spec §4.7).

The guard is `TeachingUser` — instructors and directors. Students are refused outright, as with
the other course-wide reports: these list other people. What a caller may see is decided in the
service, on the server, for every route including the exports (see `service.py`).
"""

import uuid
from datetime import date
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DBSession, TeachingUser
from app.core.identity.principal import Principal
from app.features.reporting.workspace import export, service
from app.features.reporting.workspace.filters import ReportFilters, resolve_scope
from app.features.reporting.workspace.schemas import (
    ReportExamList,
    ReportExamStudents,
    ReportMatrix,
    ReportOverview,
    ReportSection,
    ReportSections,
    ReportSessionDetail,
    ReportSessionList,
    ReportStudentDetail,
    ReportStudentTable,
    ReportThresholds,
)
from app.features.reporting.workspace.tables import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    TableQuery,
)

router = APIRouter(prefix="/reports", tags=["reports"])


def report_filters(
    semester_id: Annotated[uuid.UUID, Query()],
    course_id: Annotated[uuid.UUID, Query()],
    section_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> ReportFilters:
    return ReportFilters(semester_id, course_id, section_id, date_from, date_to)


def table_query(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    sort: Annotated[str | None, Query(max_length=64)] = None,
    direction: Annotated[Literal["asc", "desc"], Query(alias="dir")] = "asc",
    q: Annotated[str, Query(max_length=100)] = "",
) -> TableQuery:
    return TableQuery(page, page_size, sort, direction == "desc", q)


Filters = Annotated[ReportFilters, Depends(report_filters)]
Table = Annotated[TableQuery, Depends(table_query)]
StudentStatus = Literal["ok", "warning", "drop", "at_risk"]
Enrollment = Literal["enrolled", "dropped"]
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


# -- filters ------------------------------------------------------------------------------------


@router.get("/sections", response_model=ReportSections)
async def report_sections(
    principal: TeachingUser,
    session: DBSession,
    semester_id: Annotated[uuid.UUID, Query()],
    course_id: Annotated[uuid.UUID, Query()],
) -> ReportSections:
    """The sections of a course this caller can see this semester — the third filter."""
    scope = await resolve_scope(session, principal, ReportFilters(semester_id, course_id))
    return ReportSections(
        sections=[ReportSection.model_validate(section) for section in scope.sections]
    )


# -- the tabs -----------------------------------------------------------------------------------


@router.get("/overview", response_model=ReportOverview)
async def report_overview(
    principal: TeachingUser, session: DBSession, filters: Filters
) -> ReportOverview:
    """The summary tiles. Threshold counts use the official absence count."""
    return ReportOverview.model_validate(await service.overview(session, principal, filters))


@router.get("/matrix", response_model=ReportMatrix)
async def report_matrix(
    principal: TeachingUser,
    session: DBSession,
    filters: Filters,
    table: Table,
    status: Annotated[StudentStatus | None, Query()] = None,
    enrollment: Annotated[Enrollment | None, Query()] = None,
) -> ReportMatrix:
    """Students down, sessions across. Draft sessions are columns too, marked, and count for
    nothing; the trailing totals are the official semester figures."""
    columns, page, limits = await service.attendance_matrix(
        session, principal, filters, table, status=status, enrollment=enrollment
    )
    return ReportMatrix.model_validate(
        {
            "sessions": columns,
            "rows": page.rows,
            "total": page.total,
            "page": page.page,
            "page_size": page.page_size,
            "thresholds": ReportThresholds.model_validate(limits),
        }
    )


@router.get("/students", response_model=ReportStudentTable)
async def report_students(
    principal: TeachingUser,
    session: DBSession,
    filters: Filters,
    table: Table,
    status: Annotated[StudentStatus | None, Query()] = None,
    enrollment: Annotated[Enrollment | None, Query()] = None,
) -> ReportStudentTable:
    page, limits = await service.students_table(
        session, principal, filters, table, status=status, enrollment=enrollment
    )
    return ReportStudentTable.model_validate(
        {
            "rows": page.rows,
            "total": page.total,
            "page": page.page,
            "page_size": page.page_size,
            "thresholds": ReportThresholds.model_validate(limits),
        }
    )


@router.get("/students/{student_id}", response_model=ReportStudentDetail)
async def report_student(
    student_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    semester_id: Annotated[uuid.UUID, Query()],
    course_id: Annotated[uuid.UUID, Query()],
) -> ReportStudentDetail:
    """One student's full record in this course. 404 unless they are in a section the caller
    can see; students cannot reach this at all (they read their own via /api/me/records)."""
    detail = await service.student_detail(
        session, principal, ReportFilters(semester_id, course_id), student_id
    )
    return ReportStudentDetail.model_validate(detail)


@router.get("/exams", response_model=ReportExamList)
async def report_exams(
    principal: TeachingUser, session: DBSession, filters: Filters, table: Table
) -> ReportExamList:
    page = await service.exam_list(session, principal, filters, table)
    return ReportExamList.model_validate(page)


@router.get("/exams/{exam_id}/students", response_model=ReportExamStudents)
async def report_exam_students(
    exam_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    table: Table,
    group: Annotated[Literal["all", "present", "absent", "flagged"], Query()] = "all",
    section_id: Annotated[uuid.UUID | None, Query()] = None,
) -> ReportExamStudents:
    """The post-exam report as one table — spec §4.7 A's three lists are its groups."""
    header, page = await service.exam_students(
        session, principal, exam_id, table, group=group, section_id=section_id
    )
    return ReportExamStudents.model_validate(
        {
            "exam": header.exam,
            "groups": header.groups,
            "unattributed": header.unattributed,
            "rows": page.rows,
            "total": page.total,
            "page": page.page,
            "page_size": page.page_size,
        }
    )


@router.get("/sessions", response_model=ReportSessionList)
async def report_sessions(
    principal: TeachingUser,
    session: DBSession,
    filters: Filters,
    table: Table,
    status: Annotated[Literal["active", "ended", "finalized"] | None, Query()] = None,
) -> ReportSessionList:
    page = await service.session_list(session, principal, filters, table, status=status)
    return ReportSessionList.model_validate(page)


@router.get("/sessions/{session_id}/students", response_model=ReportSessionDetail)
async def report_session_students(
    session_id: uuid.UUID, principal: TeachingUser, session: DBSession, table: Table
) -> ReportSessionDetail:
    header, page = await service.session_students(session, principal, session_id, table)
    return ReportSessionDetail.model_validate(
        {
            "session": header,
            "rows": page.rows,
            "total": page.total,
            "page": page.page,
            "page_size": page.page_size,
        }
    )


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
