"""The report workspace (spec §4.7 D, extended): Overview, Attendance Matrix, Students, Exams and
Sessions for one Semester → Course, optionally one section and a date range.

The rules the four original reports follow hold here too (see
`features/reporting/services/report_service.py`):

* **Pulled, never pushed, and read-only.** Nothing here writes, sends or queues.
* **A live query, never a document.** No table, no cache, no stored totals.
* **One count.** A student's absences are `absence_automation.final_absence_counts`, the number
  §4.6 acted on, course-wide (D-REP-6); the rate's denominator is their own settled records
  (D-REP-3). Those totals are for the semester; the date range narrows which sessions and exams
  a view lists, never the official count.
* **Only final records count.** Draft sessions appear in the matrix and the sessions list, marked
  as drafts, and contribute nothing to a total.
* **Scope is server-side**: `resolve_scope` for course views, Phase 8's `load_for` for an exam,
  and the visible sections for a session. Students are refused by the route guard.
"""

# The workspace's views, one module each; this module re-exports them, so the routes keep one
# entry point.
from app.features.reporting.workspace.services.exam_view_service import exam_list as exam_list
from app.features.reporting.workspace.services.exam_view_service import (
    exam_students as exam_students,
)
from app.features.reporting.workspace.services.matrix_service import (
    attendance_matrix as attendance_matrix,
)
from app.features.reporting.workspace.services.overview_service import overview as overview
from app.features.reporting.workspace.services.session_view_service import (
    session_list as session_list,
)
from app.features.reporting.workspace.services.session_view_service import (
    session_students as session_students,
)
from app.features.reporting.workspace.services.student_detail_service import (
    student_detail as student_detail,
)
from app.features.reporting.workspace.services.students_service import (
    students_table as students_table,
)
