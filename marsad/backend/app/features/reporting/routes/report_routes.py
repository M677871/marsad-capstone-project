"""Route table: each path mapped to its handler in report_controller."""

from fastapi import APIRouter

from app.features.reporting.controllers import report_controller
from app.features.reporting.dto import (
    CourseHistoryResponse,
    DailyDigestResponse,
    ExamReportResponse,
    HistoryIndexResponse,
    SemesterSummaryResponse,
    StudentRecordsResponse,
)
from app.features.reporting.workspace import router as workspace_router

router = APIRouter(tags=["reports"])

# The report workspace (Overview, Matrix, Students, Exams, Sessions, exports): workspace/.
router.include_router(workspace_router)

router.add_api_route(
    "/reports/exams/{exam_id}",
    report_controller.post_exam_report,
    methods=["GET"],
    response_model=ExamReportResponse,
)
router.add_api_route(
    "/reports/daily",
    report_controller.daily_digest,
    methods=["GET"],
    response_model=DailyDigestResponse,
)
router.add_api_route(
    "/reports/semester",
    report_controller.semester_summary,
    methods=["GET"],
    response_model=SemesterSummaryResponse,
)
router.add_api_route(
    "/reports/history",
    report_controller.history_index,
    methods=["GET"],
    response_model=HistoryIndexResponse,
)
router.add_api_route(
    "/reports/history/course",
    report_controller.course_history,
    methods=["GET"],
    response_model=CourseHistoryResponse,
)
router.add_api_route(
    "/me/records",
    report_controller.my_records,
    methods=["GET"],
    response_model=StudentRecordsResponse,
)
