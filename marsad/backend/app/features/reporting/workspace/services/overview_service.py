from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.absence_automation import DropPromptStatus
from app.features.attendance import AttendanceSessionStatus, AttendanceStatus
from app.features.proctoring import ProctoringReviewStatus
from app.features.reporting.workspace.repositories import (
    attendance_repository,
    automation_repository,
    exam_repository,
    roster_repository,
)
from app.features.reporting.workspace.services.report_filters import ReportFilters, resolve_scope
from app.features.reporting.workspace.services.report_rows import Overview, rate
from app.features.reporting.workspace.services.students_service import student_rows
from app.shared.middleware.authenticate import Principal


async def overview(session: AsyncSession, principal: Principal, filters: ReportFilters) -> Overview:
    scope = await resolve_scope(session, principal, filters)
    roster = await roster_repository.roster(session, scope)
    rows, limits = await student_rows(session, scope, roster)
    enrolled = [row for row in rows if row.enrollment_status == "enrolled"]

    sessions = await attendance_repository.sessions_in_scope(session, scope)
    finalized = [s.id for s in sessions if s.status is AttendanceSessionStatus.FINALIZED]
    tallies = await attendance_repository.session_tallies(session, finalized, scope.section_ids)
    present = sum(t.get(AttendanceStatus.PRESENT, 0) for t in tallies.values())
    settled = sum(sum(t.values()) for t in tallies.values())

    exams = await exam_repository.exams_in_scope(session, scope)
    events = await exam_repository.exam_events(
        session, [exam.id for exam in exams], student_ids=[row.student_id for row in rows]
    )
    prompts = await automation_repository.prompt_tallies(session, scope)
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
