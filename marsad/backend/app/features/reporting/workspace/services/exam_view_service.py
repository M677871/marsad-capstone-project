"""The Exams tab, and one exam as a table (the post-exam report, spec §4.7 A)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import PreAttendanceStatus, ProctoringReviewStatus
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.proctoring import ExamSession, ProctoringEvent, exam_service
from app.features.reporting.workspace.repositories import (
    audit_repository,
    exam_repository,
    roster_repository,
    section_repository,
)
from app.features.reporting.workspace.services import table_paging
from app.features.reporting.workspace.services.report_filters import ReportFilters, resolve_scope
from app.features.reporting.workspace.services.report_rows import (
    ExamRow,
    ExamStudentRow,
    ExamStudents,
)
from app.features.reporting.workspace.services.row_builders import event_entry
from app.features.reporting.workspace.services.table_paging import TablePage, TableQuery

EXAM_SORT_KEYS: dict[str, Any] = {
    "start_time": lambda r: r.start_time,
    "status": lambda r: r.status,
    "roster": lambda r: r.roster,
    "present": lambda r: r.present,
    "absent": lambda r: r.absent,
    "flagged_students": lambda r: r.flagged_students,
    "events_unreviewed": lambda r: r.events_unreviewed,
}


def _exam_row(
    exam: ExamSession,
    section_names: list[str],
    tally: dict[PreAttendanceStatus, int],
    events: Sequence[ProctoringEvent],
) -> ExamRow:
    return ExamRow(
        exam_id=exam.id,
        start_time=exam.start_time,
        scheduled_end=exam.scheduled_end,
        ended_at=exam.ended_at,
        status=exam.status.value,
        section_names=section_names,
        roster=sum(tally.values()),
        present=tally.get(PreAttendanceStatus.PRESENT, 0),
        absent=tally.get(PreAttendanceStatus.ABSENT, 0),
        pending=tally.get(PreAttendanceStatus.PENDING, 0),
        flagged_students=len({e.student_id for e in events if e.student_id is not None}),
        events=len(events),
        events_unreviewed=sum(
            1 for e in events if e.review_status is ProctoringReviewStatus.UNREVIEWED
        ),
        provisional=exam.ended_at is None,
    )


async def exam_list(
    session: AsyncSession, principal: Principal, filters: ReportFilters, query: TableQuery
) -> TablePage[ExamRow]:
    scope = await resolve_scope(session, principal, filters)
    exams = await exam_repository.exams_in_scope(session, scope)
    exam_ids = [exam.id for exam in exams]
    tallies = await exam_repository.exam_tallies(session, exam_ids, scope.section_ids)
    roster_ids = [e.student.id for e in await roster_repository.roster(session, scope)]
    events = await exam_repository.exam_events(session, exam_ids, student_ids=roster_ids)
    by_exam: dict[uuid.UUID, list[ProctoringEvent]] = {}
    for event in events:
        by_exam.setdefault(event.exam_session_id, []).append(event)
    rows = [
        _exam_row(
            exam,
            [s.section_name for s in scope.sections if s.id in exam.course_section_ids],
            tallies.get(exam.id, {}),
            by_exam.get(exam.id, []),
        )
        for exam in exams
    ]
    return table_paging.apply(
        rows,
        query
        if query.sort
        else TableQuery(query.page, query.page_size, "start_time", True, query.search),
        sort_keys=EXAM_SORT_KEYS,
        default_sort="start_time",
        search_text=lambda row: row.search_text,
    )


EXAM_STUDENT_SORT_KEYS: dict[str, Any] = {
    "name": lambda r: r.name.casefold(),
    "student_number": lambda r: r.student_number,
    "section": lambda r: r.section_name,
    "result": lambda r: r.result,
    "arrival": lambda r: r.arrival,
    "confidence": lambda r: r.confidence,
    "flag_count": lambda r: r.flag_count,
    "unreviewed": lambda r: r.unreviewed,
}


async def exam_students(
    session: AsyncSession,
    principal: Principal,
    exam_id: uuid.UUID,
    query: TableQuery,
    *,
    group: str = "all",
    section_id: uuid.UUID | None = None,
) -> tuple[ExamStudents, TablePage[ExamStudentRow]]:
    """The post-exam report as one table, a row per student (spec §4.7 A's three lists are its
    three groups). Phase 8's own access check decides who may open it, and rows are limited to
    the caller's visible sections."""
    exam = await exam_service.load_for(session, principal, exam_id)
    visible = (await section_repository.visible_section_id_set(session, principal)).intersection(
        exam.course_section_ids
    )
    if section_id is not None:
        if section_id not in visible:
            raise APIError(404, "section_not_found", "No such section")
        visible = {section_id}
    results = await exam_repository.exam_results(session, exam, visible)
    events = await exam_repository.exam_events(
        session, [exam.id], student_ids=[student.id for _, student, _ in results]
    )
    names = await audit_repository.actor_names(
        session, principal.university.id, (e.reviewed_by for e in events)
    )
    by_student: dict[uuid.UUID | None, list[ProctoringEvent]] = {}
    for event in events:
        by_student.setdefault(event.student_id, []).append(event)

    rows = []
    for result, student, section in results:
        mine = by_student.get(student.id, [])
        rows.append(
            ExamStudentRow(
                student_id=student.id,
                student_number=student.student_number,
                name=student.name,
                section_name=section.section_name,
                result=result.status.value,
                arrival=result.first_detected_at,
                confidence=result.confidence,
                seat_zone=None,
                cameras=sorted({event_entry(e, names).camera_label or e.camera_id for e in mine}),
                flag_count=len(mine),
                flag_types=sorted({e.event_type.value for e in mine}),
                unreviewed=_reviewed(mine, ProctoringReviewStatus.UNREVIEWED),
                confirmed=_reviewed(mine, ProctoringReviewStatus.CONFIRMED),
                dismissed=_reviewed(mine, ProctoringReviewStatus.DISMISSED),
                events=[event_entry(e, names) for e in mine],
            )
        )
    groups = {
        "all": len(rows),
        "present": sum(1 for r in rows if r.result == "present"),
        "absent": sum(1 for r in rows if r.result == "absent"),
        "flagged": sum(1 for r in rows if r.flag_count),
    }
    chosen = {
        "present": [r for r in rows if r.result == "present"],
        "absent": [r for r in rows if r.result == "absent"],
        "flagged": [r for r in rows if r.flag_count],
    }.get(group, rows)
    tally: dict[PreAttendanceStatus, int] = {}
    for result, _, _ in results:
        tally[result.status] = tally.get(result.status, 0) + 1
    names_of_sections = sorted({section.section_name for _, _, section in results})
    header = ExamStudents(
        exam=_exam_row(exam, names_of_sections, tally, events),
        groups=groups,
        unattributed=[event_entry(e, names) for e in by_student.get(None, [])],
    )
    page = table_paging.apply(
        chosen,
        query,
        sort_keys=EXAM_STUDENT_SORT_KEYS,
        default_sort="name",
        search_text=lambda row: row.search_text,
    )
    return header, page


def _reviewed(events: Sequence[ProctoringEvent], status: ProctoringReviewStatus) -> int:
    return sum(1 for event in events if event.review_status is status)
