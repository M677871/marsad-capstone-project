"""Route table: each path mapped to its handler in view_controller."""

from fastapi import APIRouter

from app.features.reporting.workspace.controllers import view_controller
from app.features.reporting.workspace.dto import (
    ReportExamList,
    ReportExamStudents,
    ReportMatrix,
    ReportOverview,
    ReportSections,
    ReportSessionDetail,
    ReportSessionList,
    ReportStudentDetail,
    ReportStudentTable,
)

router = APIRouter(prefix="/reports", tags=["reports"])

router.add_api_route(
    "/sections", view_controller.report_sections, methods=["GET"], response_model=ReportSections
)
router.add_api_route(
    "/overview", view_controller.report_overview, methods=["GET"], response_model=ReportOverview
)
router.add_api_route(
    "/matrix", view_controller.report_matrix, methods=["GET"], response_model=ReportMatrix
)
router.add_api_route(
    "/students", view_controller.report_students, methods=["GET"], response_model=ReportStudentTable
)
router.add_api_route(
    "/students/{student_id}",
    view_controller.report_student,
    methods=["GET"],
    response_model=ReportStudentDetail,
)
router.add_api_route(
    "/exams", view_controller.report_exams, methods=["GET"], response_model=ReportExamList
)
router.add_api_route(
    "/exams/{exam_id}/students",
    view_controller.report_exam_students,
    methods=["GET"],
    response_model=ReportExamStudents,
)
router.add_api_route(
    "/sessions", view_controller.report_sessions, methods=["GET"], response_model=ReportSessionList
)
router.add_api_route(
    "/sessions/{session_id}/students",
    view_controller.report_session_students,
    methods=["GET"],
    response_model=ReportSessionDetail,
)
