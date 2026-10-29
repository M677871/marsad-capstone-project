"""One student's full record in a course: sessions, §4.6 history, exams, manual actions."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.reporting.workspace.repositories import (
    attendance_repository,
    audit_repository,
    automation_repository,
    exam_repository,
    roster_repository,
)
from app.features.reporting.workspace.services.report_filters import (
    ReportFilters,
    ReportScope,
    resolve_scope,
)
from app.features.reporting.workspace.services.report_rows import (
    EventEntry,
    ExamHistoryEntry,
    NotificationEntry,
    OverrideEntry,
    PromptEntry,
    StudentDetail,
    TimelineEntry,
)
from app.features.reporting.workspace.services.row_builders import (
    event_entry,
    record_actors,
    record_cell,
    session_column,
)
from app.features.reporting.workspace.services.students_service import student_rows


async def student_detail(
    session: AsyncSession, principal: Principal, filters: ReportFilters, student_id: uuid.UUID
) -> StudentDetail:
    """Everything this course holds about one student this semester: every session, the §4.6
    history (warning, prompts, decisions, every notice and whether it was really sent), each exam
    with its flags, and every manual action. 404 unless the student is in a section the caller
    can see."""
    scope = await resolve_scope(session, principal, filters)
    entry = next(
        (e for e in await roster_repository.roster(session, scope) if e.student.id == student_id),
        None,
    )
    if entry is None:
        raise APIError(404, "student_not_found", "No such student in this course")
    [row], limits = await student_rows(session, scope, [entry])

    every_session = await attendance_repository.sessions_in_scope(session, scope, use_dates=False)
    theirs = [s for s in every_session if entry.section.id in s.section_ids]
    records = await attendance_repository.attendance_records(
        session, [s.id for s in theirs], [student_id]
    )
    prompts = (await automation_repository.drop_prompts(session, scope, [student_id])).get(
        student_id, []
    )
    state = (await automation_repository.automation_states(session, scope, [student_id])).get(
        student_id
    )
    exams = await exam_repository.exam_history(session, scope, student_id)
    events = await exam_repository.exam_events(
        session,
        [exam.id for _, exam in exams],
        student_ids=[student_id],
        include_unattributed=False,
    )
    overrides = await audit_repository.overrides_for(
        session,
        student_id,
        session_ids=[s.id for s in theirs],
        prompt_ids=[p.id for p in prompts],
    )
    notices = await audit_repository.notifications_for(session, scope, student_id)
    names = await audit_repository.actor_names(
        session,
        scope.course.university_id,
        [
            *record_actors(list(records.values())),
            *(p.decided_by for p in prompts),
            *(e.reviewed_by for e in events),
            *(o.performed_by for o in overrides),
        ],
    )

    by_exam: dict[uuid.UUID, list[EventEntry]] = {}
    for event in events:
        by_exam.setdefault(event.exam_session_id, []).append(event_entry(event, names))
    # The timeline lists every session of the student's section, not just the visible slice
    # of the filter: a student's own history is read whole.
    full_scope = ReportScope(
        course=scope.course,
        semester=scope.semester,
        sections=[entry.section],
        course_section_ids=scope.course_section_ids,
        date_from=None,
        date_to=None,
        timezone=scope.timezone,
    )
    return StudentDetail(
        student=row,
        thresholds=limits,
        count_at_last_no=state.count_at_last_no if state else None,
        timeline=[
            TimelineEntry(
                session=session_column(s, full_scope),
                cell=record_cell(records.get((student_id, s.id)), names),
            )
            for s in theirs
        ],
        prompts=[
            PromptEntry(
                id=p.id,
                status=p.status.value,
                absence_count=p.absence_count,
                created_at=p.created_at,
                decided_at=p.decided_at,
                decided_by_name=names.get(p.decided_by) if p.decided_by else None,
                reason=p.reason,
                last_error=p.last_error,
            )
            for p in prompts
        ],
        notifications=[
            NotificationEntry(
                id=n.id,
                type=n.type.value,
                channel=n.channel.value,
                status=n.status.value,
                recipient_type=n.recipient_type.value,
                created_at=n.created_at,
                sent_at=n.sent_at,
                error=n.error,
            )
            for n in notices
        ],
        exams=[
            ExamHistoryEntry(
                exam_id=exam.id,
                start_time=exam.start_time,
                exam_status=exam.status.value,
                result=result.status.value,
                first_detected_at=result.first_detected_at,
                confidence=result.confidence,
                events=by_exam.get(exam.id, []),
            )
            for result, exam in exams
        ],
        overrides=[
            OverrideEntry(
                id=o.id,
                action_type=o.action_type,
                timestamp=o.timestamp,
                performed_by_name=names.get(o.performed_by),
                performed_by_role=o.performed_by_role,
                reason=o.reason,
                session_id=_uuid_or_none(o.details.get("session_id")),
                previous=_str_or_none(o.details.get("from")),
                new=_str_or_none(o.details.get("to")),
            )
            for o in overrides
        ],
    )


def _uuid_or_none(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def _str_or_none(value: object) -> str | None:
    return str(value) if value is not None else None
