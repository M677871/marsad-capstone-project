"""Reports (spec §4.7). Four pulled views, and a student's own record.

Every endpoint here is a **GET that changes nothing**. That is not an accident of the design —
§4.7 exists to draw a line against §4.5 and §4.6, whose whole job is to push messages out. A
report is read when somebody chooses to read it, and reading one sends no email, queues no
WhatsApp and writes no row.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.dependencies import DBSession, TeachingUser, UniversityUser
from app.core.dto import CourseSummary, SemesterSummary
from app.features.reporting.dto import (
    CourseHistoryResponse,
    DailyDigestResponse,
    DigestAbsenceResponse,
    ExamReportResponse,
    HistoryIndexResponse,
    PastExamResponse,
    PastSessionResponse,
    SemesterCoursesResponse,
    SemesterRowResponse,
    SemesterSummaryResponse,
    StudentAttendanceRowResponse,
    StudentCourseRecordResponse,
    StudentExamRowResponse,
    StudentRecordsResponse,
)
from app.features.reporting.services import report_service as reporting_service
from app.features.reporting.workspace import router as workspace_router

router = APIRouter(tags=["reports"])
# The report workspace (Overview, Matrix, Students, Exams, Sessions, exports): workspace/.
router.include_router(workspace_router)


@router.get("/reports/exams/{exam_id}", response_model=ExamReportResponse)
async def post_exam_report(
    exam_id: uuid.UUID, principal: TeachingUser, session: DBSession
) -> ExamReportResponse:
    """Spec §4.7 A: present, absent, and flagged for review, for one exam.

    Readable the moment the exam ends and permanently afterwards, because it is a query — there
    is no generated document that could go missing or go stale.
    """
    report = await reporting_service.exam_report(session, principal, exam_id)
    return ExamReportResponse.model_validate(report)


@router.get("/reports/daily", response_model=DailyDigestResponse)
async def daily_digest(
    principal: TeachingUser,
    session: DBSession,
    course_id: Annotated[uuid.UUID, Query()],
    day: Annotated[date, Query(alias="date")],
) -> DailyDigestResponse:
    """Spec §4.7 B: who was absent in this course on this day."""
    digest = await reporting_service.daily_digest(session, principal, course_id=course_id, day=day)
    return DailyDigestResponse(
        course=CourseSummary.model_validate(digest.course),
        date=digest.day,
        absences=[DigestAbsenceResponse.model_validate(a) for a in digest.absences],
        sessions_finalized=digest.sessions_finalized,
        sessions_awaiting_finalization=digest.sessions_awaiting_finalization,
    )


@router.get("/reports/semester", response_model=SemesterSummaryResponse)
async def semester_summary(
    principal: TeachingUser,
    session: DBSession,
    course_id: Annotated[uuid.UUID, Query()],
    semester_id: Annotated[uuid.UUID, Query()],
) -> SemesterSummaryResponse:
    """Spec §4.7 C: every student with at least one absence, with their total and rate.

    The total is `final_absence_count`, the same function §4.6 uses to decide on a warning
    letter, so this report and that letter can never disagree.
    """
    summary = await reporting_service.semester_summary(
        session, principal, course_id=course_id, semester_id=semester_id
    )
    return SemesterSummaryResponse(
        course=CourseSummary.model_validate(summary.course),
        semester=SemesterSummary.model_validate(summary.semester),
        rows=[SemesterRowResponse.model_validate(row) for row in summary.rows],
        students_considered=summary.students_considered,
    )


@router.get("/reports/history", response_model=HistoryIndexResponse)
async def history_index(principal: TeachingUser, session: DBSession) -> HistoryIndexResponse:
    """Spec §4.7 D, first step: the semesters and courses this caller can open."""
    index = await reporting_service.history_index(session, principal)
    return HistoryIndexResponse(
        semesters=[
            SemesterCoursesResponse(
                semester=SemesterSummary.model_validate(semester),
                courses=[
                    CourseSummary.model_validate(course)
                    for course in index.courses_by_semester[semester.id]
                ],
            )
            for semester in index.semesters
        ]
    )


@router.get("/reports/history/course", response_model=CourseHistoryResponse)
async def course_history(
    principal: TeachingUser,
    session: DBSession,
    course_id: Annotated[uuid.UUID, Query()],
    semester_id: Annotated[uuid.UUID, Query()],
) -> CourseHistoryResponse:
    """Spec §4.7 D, second step: past exams and past sessions, each openable in full."""
    history = await reporting_service.course_history(
        session, principal, course_id=course_id, semester_id=semester_id
    )
    return CourseHistoryResponse(
        course=CourseSummary.model_validate(history.course),
        semester=SemesterSummary.model_validate(history.semester),
        exams=[PastExamResponse.model_validate(exam) for exam in history.exams],
        sessions=[PastSessionResponse.model_validate(s) for s in history.sessions],
    )


@router.get("/me/records", response_model=StudentRecordsResponse)
async def my_records(principal: UniversityUser, session: DBSession) -> StudentRecordsResponse:
    """A student's own attendance and exam record (spec §4.1).

    There is no student id in the path. The only record this can return is the one belonging to
    the token that asked for it, so "students see only their own records" is a property of the
    endpoint's shape rather than a check that could be forgotten.
    """
    records = await reporting_service.student_records(session, principal)
    return StudentRecordsResponse(
        courses=[
            StudentCourseRecordResponse(
                course=CourseSummary.model_validate(row.course),
                semester=SemesterSummary.model_validate(row.semester),
                absences=row.absences,
                occasions=row.occasions,
                attendance_rate=row.attendance_rate,
            )
            for row in records.courses
        ],
        sessions=[StudentAttendanceRowResponse.model_validate(r) for r in records.sessions],
        exams=[StudentExamRowResponse.model_validate(r) for r in records.exams],
    )
