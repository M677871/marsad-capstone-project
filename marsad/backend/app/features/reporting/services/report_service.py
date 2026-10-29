"""The four reports of spec §4.7 — every one of them a live query.

Two rules govern this whole module, and both come straight from the spec.

**Nothing here is stored.** Spec §4.7 ends by saying the reports are queries over `attendance`,
`exam_pre_attendance` and `proctoring_events`, with "no separate reports table duplicating this
data". So there is no cache, no snapshot and no materialised total. Reopening a report a year
later re-reads the records; if an instructor corrected one in between, the report says so,
because the records are the truth and the report is only a view of them.

**Nothing here is pushed.** §4.7 draws a hard line against §4.5 and §4.6: warning letters and
exam-absence notices go out by email and WhatsApp the moment they happen, and *everything in
this module is the opposite* — an instructor pulls it when they choose to. This module
therefore sends nothing, queues nothing and touches `notifications_log` not at all.

One consequence worth stating plainly: the absence count in the semester summary is
`absence_automation.final_absence_count` — literally the function §4.6 uses to decide whether
to send a warning letter. Writing a second count here would eventually produce a report that
disagrees with a letter a student had already received, and there would be no way to tell which
of the two was wrong (D-REP-2).
"""

# The reporting feature's public API. Each report lives in its own service module
# (docs/ARCHITECTURE_REFACTOR.md R6); this module re-exports them, so callers keep one entry
# point.
from app.features.reporting.services.daily_digest_service import DailyDigest as DailyDigest
from app.features.reporting.services.daily_digest_service import DigestAbsence as DigestAbsence
from app.features.reporting.services.daily_digest_service import daily_digest as daily_digest
from app.features.reporting.services.exam_report_service import ExamAttendee as ExamAttendee
from app.features.reporting.services.exam_report_service import ExamReport as ExamReport
from app.features.reporting.services.exam_report_service import FlaggedEvent as FlaggedEvent
from app.features.reporting.services.exam_report_service import FlaggedStudent as FlaggedStudent
from app.features.reporting.services.exam_report_service import exam_report as exam_report
from app.features.reporting.services.history_service import CourseHistory as CourseHistory
from app.features.reporting.services.history_service import HistoryIndex as HistoryIndex
from app.features.reporting.services.history_service import PastExam as PastExam
from app.features.reporting.services.history_service import PastSession as PastSession
from app.features.reporting.services.history_service import course_history as course_history
from app.features.reporting.services.history_service import history_index as history_index
from app.features.reporting.services.semester_summary_service import SemesterRow as SemesterRow
from app.features.reporting.services.semester_summary_service import (
    SemesterSummary as SemesterSummary,
)
from app.features.reporting.services.semester_summary_service import (
    semester_summary as semester_summary,
)
from app.features.reporting.services.student_records_service import (
    StudentAttendanceRow as StudentAttendanceRow,
)
from app.features.reporting.services.student_records_service import (
    StudentCourseRecord as StudentCourseRecord,
)
from app.features.reporting.services.student_records_service import StudentExamRow as StudentExamRow
from app.features.reporting.services.student_records_service import StudentRecords as StudentRecords
from app.features.reporting.services.student_records_service import (
    student_records as student_records,
)
