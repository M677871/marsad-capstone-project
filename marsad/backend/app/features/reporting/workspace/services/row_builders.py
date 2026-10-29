"""How a record becomes a cell, a column or an event entry: the pieces several views share."""

from __future__ import annotations

from collections.abc import Sequence

from app.core.enums import AttendanceReviewStatus, AttendanceSessionStatus
from app.features.attendance import Attendance, AttendanceSession
from app.features.proctoring import ProctoringEvent
from app.features.reporting.workspace.services.report_filters import ReportScope
from app.features.reporting.workspace.services.report_rows import (
    Cell,
    EventEntry,
    SessionColumn,
    marker,
)


def session_column(attendance: AttendanceSession, scope: ReportScope) -> SessionColumn:
    visible = [s for s in scope.sections if s.id in attendance.section_ids]
    return SessionColumn(
        session_id=attendance.id,
        session_date=attendance.session_date,
        start_time=attendance.start_time,
        end_time=attendance.end_time,
        status=attendance.status.value,
        finalized=attendance.status is AttendanceSessionStatus.FINALIZED,
        source=attendance.source.value,
        section_ids=[s.id for s in visible],
        section_names=[s.section_name for s in visible],
    )


def record_cell(record: Attendance | None, names: dict[str, str]) -> Cell | None:
    if record is None:
        return None
    by, actor = marker(record.marked_by)
    return Cell(
        status=record.status,
        overridden=record.review_status is AttendanceReviewStatus.OVERRIDDEN,
        review_status=record.review_status.value,
        marked_by=by,
        marked_by_name=names.get(actor) if actor else None,
        confidence=record.confidence,
        timestamp=record.timestamp,
    )


def record_actors(records: Sequence[Attendance]) -> list[str | None]:
    return [marker(record.marked_by)[1] for record in records]


def event_entry(event: ProctoringEvent, names: dict[str, str]) -> EventEntry:
    label = event.details.get("camera") if isinstance(event.details, dict) else None
    return EventEntry(
        id=event.id,
        event_type=event.event_type.value,
        timestamp=event.timestamp,
        ended_at=event.ended_at,
        confidence=event.confidence,
        review_status=event.review_status.value,
        camera_id=event.camera_id,
        camera_label=label if isinstance(label, str) else None,
        reviewed_by_name=names.get(event.reviewed_by) if event.reviewed_by else None,
        reviewed_at=event.reviewed_at,
    )
