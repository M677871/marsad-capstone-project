"""The Students tab, and the per-student rows every course view is built on."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.services.principal import Principal
from app.features.absence_automation import state_machine as absence_automation
from app.features.reporting.repositories import scope_repository
from app.features.reporting.workspace.repositories import (
    attendance_repository,
    audit_repository,
    automation_repository,
    exam_repository,
    roster_repository,
)
from app.features.reporting.workspace.services import table_paging
from app.features.reporting.workspace.services.report_filters import (
    ReportFilters,
    ReportScope,
    resolve_scope,
)
from app.features.reporting.workspace.services.report_rows import (
    StudentRow,
    Thresholds,
    rate,
    threshold_status,
)
from app.features.reporting.workspace.services.table_paging import TablePage, TableQuery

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


async def course_thresholds(session: AsyncSession, course_id: uuid.UUID) -> Thresholds:
    """The course's thresholds, from the same function §4.6 decides with."""
    values = await absence_automation.thresholds_for(session, course_id)
    configured = await automation_repository.configured_thresholds(session, course_id)
    return Thresholds(
        warning=values.warning,
        drop=values.drop,
        re_ask=values.re_ask,
        is_default=configured is None,
    )


async def student_rows(
    session: AsyncSession, scope: ReportScope, roster: Sequence[roster_repository.RosterEntry]
) -> tuple[list[StudentRow], Thresholds]:
    """Every figure the Students tab shows, for a whole roster in a fixed number of queries."""
    limits = await course_thresholds(session, scope.course.id)
    ids = [entry.student.id for entry in roster]
    if not ids:
        return [], limits
    absences = await absence_automation.final_absence_counts(
        session, student_ids=ids, course_id=scope.course.id, semester_id=scope.semester.id
    )
    occasions = await scope_repository.settled_occasions_by_student(
        session, student_ids=ids, course_id=scope.course.id, semester_id=scope.semester.id
    )
    attended = await attendance_repository.present_counts(session, scope, ids)
    seen = await attendance_repository.last_seen(session, scope, ids)
    states = await automation_repository.automation_states(session, scope, ids)
    prompts = await automation_repository.drop_prompts(session, scope, ids)
    missed_exams = await exam_repository.exam_absence_counts(session, scope, ids)
    course_exams = await exam_repository.exams_in_scope(
        session, scope, use_dates=False, course_wide=True
    )
    flags = await exam_repository.flag_counts(session, [exam.id for exam in course_exams], ids)
    names = await audit_repository.actor_names(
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


def filter_students(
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
    roster = await roster_repository.roster(session, scope)
    rows, limits = await student_rows(session, scope, roster)
    page = table_paging.apply(
        filter_students(rows, status=status, enrollment=enrollment),
        query,
        sort_keys=STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    return page, limits
