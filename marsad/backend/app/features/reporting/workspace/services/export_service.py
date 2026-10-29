"""Turning a workspace view into a CSV or Excel file.

An export is the view the caller is looking at, filters, search and sort included, without
paging. It is produced by the same service functions as the view, so it passes the same access
checks — there is no export path that could see more than the screen.

Two things a file must not do that a web page cannot:

* **run a formula.** A spreadsheet treats text starting with `=`, `+`, `-` or `@` as a formula,
  and a name or a reason typed into the SIS could start with one. Such text gets a leading `'`,
  and Excel cells are always written as text, never as formulas;
* **change meaning with the reader's timezone.** Times are written in the university's own
  timezone, the one the schedule is kept in.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import xlsxwriter

from app.core.enums import AttendanceStatus
from app.features.reporting.workspace.services.report_rows import (
    Cell,
    ExamRow,
    ExamStudentRow,
    MatrixRow,
    SessionColumn,
    SessionRow,
    SessionStudentRow,
    StudentRow,
)

CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class Column[RowT]:
    key: str
    header: str
    value: Callable[[RowT], Any]


def safe_text(value: object) -> object:
    """Text that a spreadsheet will show rather than evaluate."""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


class Formatter:
    def __init__(self, timezone: ZoneInfo) -> None:
        self.timezone = timezone

    def when(self, value: datetime | None) -> str:
        return value.astimezone(self.timezone).strftime("%Y-%m-%d %H:%M") if value else ""

    @staticmethod
    def day(value: date | None) -> str:
        return value.isoformat() if value else ""

    @staticmethod
    def percent(value: float | None) -> float | str:
        return round(value * 100, 1) if value is not None else ""

    @staticmethod
    def yes_no(value: object) -> str:
        return "yes" if value else "no"


def cell_text(cell: Cell | None, *, draft: bool) -> str:
    if cell is None:
        return ""
    text = "Present" if cell.status is AttendanceStatus.PRESENT else "Absent"
    if cell.overridden:
        text += " (overridden)"
    return f"{text} (draft)" if draft else text


# -- the columns of each view, keyed the way the UI names them -----------------------------------


def student_columns(f: Formatter) -> list[Column[StudentRow]]:
    return [
        Column("student_number", "Student number", lambda r: r.student_number),
        Column("name", "Name", lambda r: r.name),
        Column("section", "Section", lambda r: r.section_name),
        Column("enrollment_status", "Enrollment", lambda r: r.enrollment_status),
        Column("sessions_attended", "Sessions attended", lambda r: r.sessions_attended),
        Column("absences", "Absences (official)", lambda r: r.absences),
        Column("occasions", "Settled records", lambda r: r.occasions),
        Column("attendance_rate", "Attendance %", lambda r: f.percent(r.attendance_rate)),
        Column("threshold_status", "Threshold status", lambda r: r.threshold_status),
        Column("warning_sent", "Warning sent", lambda r: f.yes_no(r.warning_sent_at)),
        Column("warning_sent_at", "Warning sent at", lambda r: f.when(r.warning_sent_at)),
        Column("drop_prompt_status", "Drop prompt", lambda r: r.drop_prompt_status or ""),
        Column("drop_decided_at", "Decided at", lambda r: f.when(r.drop_decided_at)),
        Column("drop_decided_by", "Decided by", lambda r: r.drop_decided_by_name or ""),
        Column("exam_absences", "Exam absences", lambda r: r.exam_absences),
        Column("flags", "Flagged for review", lambda r: r.flags),
        Column("flags_unreviewed", "Unreviewed flags", lambda r: r.flags_unreviewed),
        Column("last_seen", "Last seen", lambda r: f.when(r.last_seen)),
    ]


def matrix_columns(f: Formatter, sessions: Sequence[SessionColumn]) -> list[Column[MatrixRow]]:
    columns: list[Column[MatrixRow]] = [
        Column("student_number", "Student number", lambda r: r.student.student_number),
        Column("name", "Name", lambda r: r.student.name),
        Column("section", "Section", lambda r: r.student.section_name),
    ]
    for index, session in enumerate(sessions):
        header = f.when(session.start_time) + ("" if session.finalized else " (draft)")
        columns.append(
            Column(f"session:{session.session_id}", header, _session_value(index, session))
        )
    columns += [
        Column("present", "Present (official)", lambda r: r.student.occasions - r.student.absences),
        Column("absences", "Absences (official)", lambda r: r.student.absences),
        Column("attendance_rate", "Attendance %", lambda r: f.percent(r.student.attendance_rate)),
        Column("threshold_status", "Threshold status", lambda r: r.student.threshold_status),
    ]
    return columns


def _session_value(index: int, session: SessionColumn) -> Callable[[MatrixRow], str]:
    def value(row: MatrixRow) -> str:
        return cell_text(row.cells[index], draft=not session.finalized)

    return value


def session_columns(f: Formatter) -> list[Column[SessionRow]]:
    return [
        Column("date", "Date", lambda r: f.day(r.session.session_date)),
        Column("start_time", "Starts", lambda r: f.when(r.session.start_time)),
        Column("end_time", "Ends", lambda r: f.when(r.session.end_time)),
        Column("sections", "Sections", lambda r: ", ".join(r.session.section_names)),
        Column("source", "Source", lambda r: r.session.source),
        Column("status", "Status", lambda r: r.session.status),
        Column("present", "Present", lambda r: r.present),
        Column("absent", "Absent", lambda r: r.absent),
        Column("started_by", "Started by", lambda r: r.started_by_name or ""),
        Column("finalized_at", "Finalized at", lambda r: f.when(r.finalized_at)),
        Column("finalized_by", "Finalized by", lambda r: r.finalized_by_name or ""),
    ]


def exam_columns(f: Formatter) -> list[Column[ExamRow]]:
    return [
        Column("start_time", "Started", lambda r: f.when(r.start_time)),
        Column("status", "Status", lambda r: r.status),
        Column("sections", "Sections", lambda r: ", ".join(r.section_names)),
        Column("roster", "Roster", lambda r: r.roster),
        Column("present", "Present", lambda r: r.present),
        Column("absent", "Absent", lambda r: r.absent),
        Column("pending", "Not settled", lambda r: r.pending),
        Column("flagged_students", "Students flagged for review", lambda r: r.flagged_students),
        Column("events_unreviewed", "Unreviewed flags", lambda r: r.events_unreviewed),
        Column("ended_at", "Ended", lambda r: f.when(r.ended_at)),
    ]


def exam_student_columns(f: Formatter) -> list[Column[ExamStudentRow]]:
    return [
        Column("student_number", "Student number", lambda r: r.student_number),
        Column("name", "Name", lambda r: r.name),
        Column("section", "Section", lambda r: r.section_name),
        Column("result", "Result", lambda r: r.result),
        Column("arrival", "Arrived", lambda r: f.when(r.arrival)),
        Column("confidence", "Confidence", lambda r: "" if r.confidence is None else r.confidence),
        Column("seat_zone", "Seat zone", lambda r: r.seat_zone or "not recorded"),
        Column("cameras", "Cameras", lambda r: ", ".join(r.cameras)),
        Column("flag_count", "Flagged for review", lambda r: r.flag_count),
        Column("flag_types", "Flag types", lambda r: ", ".join(r.flag_types)),
        Column("unreviewed", "Unreviewed", lambda r: r.unreviewed),
        Column("confirmed", "Confirmed", lambda r: r.confirmed),
        Column("dismissed", "Dismissed", lambda r: r.dismissed),
    ]


def session_student_columns(f: Formatter) -> list[Column[SessionStudentRow]]:
    return [
        Column("student_number", "Student number", lambda r: r.student_number),
        Column("name", "Name", lambda r: r.name),
        Column("section", "Section", lambda r: r.section_name),
        Column("status", "Status", lambda r: r.cell.status.value if r.cell else "not recorded"),
        Column("timestamp", "Time", lambda r: f.when(r.cell.timestamp) if r.cell else ""),
        Column("confidence", "Confidence", lambda r: _confidence(r.cell)),
        Column("marked_by", "Marked by", lambda r: _marked_by(r.cell)),
        Column("review_status", "Review", lambda r: r.cell.review_status if r.cell else ""),
    ]


def _confidence(cell: Cell | None) -> float | str:
    return cell.confidence if cell and cell.confidence is not None else ""


def _marked_by(cell: Cell | None) -> str:
    if cell is None:
        return ""
    if cell.marked_by == "ai":
        return "AI"
    return f"Instructor ({cell.marked_by_name})" if cell.marked_by_name else "Instructor"


# -- rendering ------------------------------------------------------------------------------------


def choose[RowT](columns: list[Column[RowT]], keys: Sequence[str] | None) -> list[Column[RowT]]:
    """Only the columns the caller has visible, in the table's own order. A matrix's session
    columns go with the matrix whichever visibility the identity columns have."""
    if not keys:
        return columns
    wanted = set(keys)
    chosen = [c for c in columns if c.key in wanted or c.key.startswith("session:")]
    return chosen or columns


def render[RowT](
    file_format: str, title: str, columns: Sequence[Column[RowT]], rows: Sequence[RowT]
) -> tuple[bytes, str]:
    headers = [column.header for column in columns]
    values = [[safe_text(column.value(row)) for column in columns] for row in rows]
    if file_format == "xlsx":
        return _xlsx(title, headers, values), XLSX_MEDIA_TYPE
    return _csv(headers, values), CSV_MEDIA_TYPE


def _csv(headers: list[str], values: list[list[object]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(values)
    # The byte-order mark makes Excel read the file as UTF-8 (names are often not ASCII).
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def _xlsx(title: str, headers: list[str], values: list[list[object]]) -> bytes:
    buffer = io.BytesIO()
    workbook = xlsxwriter.Workbook(buffer, {"in_memory": True})
    sheet = workbook.add_worksheet(re.sub(r"[\[\]:*?/\\]", " ", title)[:31] or "Report")
    bold = workbook.add_format({"bold": True})
    for column, header in enumerate(headers):
        sheet.write_string(0, column, header, bold)
    for row_number, row in enumerate(values, start=1):
        for column, value in enumerate(row):
            if isinstance(value, bool) or value is None:
                sheet.write_string(row_number, column, "" if value is None else str(value))
            elif isinstance(value, int | float):
                sheet.write_number(row_number, column, value)
            else:
                # Always text: a value that looks like a formula must never become one.
                sheet.write_string(row_number, column, str(value))
    sheet.freeze_panes(1, 0)
    sheet.autofit()
    workbook.close()
    return buffer.getvalue()


def filename(view: str, *parts: str, file_format: str) -> str:
    stem = "-".join(["mrsad", view, *parts])
    return re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("_") + f".{file_format}"
