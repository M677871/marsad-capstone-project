"""The report workspace over HTTP: every route is a GET that changes nothing (spec §4.7).

The guard is `TeachingUser` — instructors and directors. Students are refused outright, as with
the other course-wide reports: these list other people. What a caller may see is decided in the
service, on the server, for every route including the exports (see `services/workspace_service.py`).
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.core.dependencies import DBSession, TeachingUser
from app.features.reporting.workspace.dependencies import Enrollment, Filters, StudentStatus, Table
from app.features.reporting.workspace.dto import (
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
from app.features.reporting.workspace.services import workspace_service as service
from app.features.reporting.workspace.services.report_filters import ReportFilters, resolve_scope

router = APIRouter(prefix="/reports", tags=["reports"])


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
