"""The SIS-mirrored reference data (universities, people, courses, sections, timetables,
enrollments) and the sync that keeps it current.
"""

from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.reference.dependencies.reference_dependencies import Sync as Sync
    from app.features.reference.dependencies.reference_dependencies import (
        get_sync_service as get_sync_service,
    )
    from app.features.reference.dto.reference_dto import CourseSummary as CourseSummary
    from app.features.reference.dto.reference_dto import InstructorSummary as InstructorSummary
    from app.features.reference.dto.reference_dto import SemesterSummary as SemesterSummary
    from app.features.reference.dto.reference_dto import SessionCourse as SessionCourse
    from app.features.reference.dto.reference_dto import (
        SessionSectionResponse as SessionSectionResponse,
    )
    from app.features.reference.dto.reference_dto import UniversitySummary as UniversitySummary
    from app.features.reference.enums.academic_enums import DayOfWeek as DayOfWeek
    from app.features.reference.enums.academic_enums import EnrollmentStatus as EnrollmentStatus
    from app.features.reference.enums.people_enums import StudentStatus as StudentStatus
    from app.features.reference.enums.sync_enums import SyncStatus as SyncStatus
    from app.features.reference.jobs.reference_jobs import run_periodic_sync as run_periodic_sync
    from app.features.reference.models.academic import Course as Course
    from app.features.reference.models.academic import CourseSection as CourseSection
    from app.features.reference.models.academic import InstructorAssignment as InstructorAssignment
    from app.features.reference.models.academic import SectionEnrollment as SectionEnrollment
    from app.features.reference.models.academic import SectionSchedule as SectionSchedule
    from app.features.reference.models.academic import Semester as Semester
    from app.features.reference.models.people import Instructor as Instructor
    from app.features.reference.models.people import Student as Student
    from app.features.reference.models.tenant import University as University
    from app.features.reference.services.sync_service import EntityCounts as EntityCounts
    from app.features.reference.services.sync_service import SyncResult as SyncResult
    from app.features.reference.services.sync_service import SyncService as SyncService

__all__ = [
    "Course",
    "CourseSection",
    "CourseSummary",
    "DayOfWeek",
    "EnrollmentStatus",
    "EntityCounts",
    "Instructor",
    "InstructorAssignment",
    "InstructorSummary",
    "SectionEnrollment",
    "SectionSchedule",
    "Semester",
    "SemesterSummary",
    "SessionCourse",
    "SessionSectionResponse",
    "Student",
    "StudentStatus",
    "Sync",
    "SyncResult",
    "SyncService",
    "SyncStatus",
    "University",
    "UniversitySummary",
    "get_sync_service",
    "run_periodic_sync",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "Course": "app.features.reference.models.academic:Course",
        "CourseSection": "app.features.reference.models.academic:CourseSection",
        "CourseSummary": "app.features.reference.dto.reference_dto:CourseSummary",
        "DayOfWeek": "app.features.reference.enums.academic_enums:DayOfWeek",
        "EnrollmentStatus": "app.features.reference.enums.academic_enums:EnrollmentStatus",
        "EntityCounts": "app.features.reference.services.sync_service:EntityCounts",
        "Instructor": "app.features.reference.models.people:Instructor",
        "InstructorAssignment": "app.features.reference.models.academic:InstructorAssignment",
        "InstructorSummary": "app.features.reference.dto.reference_dto:InstructorSummary",
        "SectionEnrollment": "app.features.reference.models.academic:SectionEnrollment",
        "SectionSchedule": "app.features.reference.models.academic:SectionSchedule",
        "Semester": "app.features.reference.models.academic:Semester",
        "SemesterSummary": "app.features.reference.dto.reference_dto:SemesterSummary",
        "SessionCourse": "app.features.reference.dto.reference_dto:SessionCourse",
        "SessionSectionResponse": "app.features.reference.dto.reference_dto:SessionSectionResponse",
        "Student": "app.features.reference.models.people:Student",
        "StudentStatus": "app.features.reference.enums.people_enums:StudentStatus",
        "Sync": "app.features.reference.dependencies.reference_dependencies:Sync",
        "SyncResult": "app.features.reference.services.sync_service:SyncResult",
        "SyncService": "app.features.reference.services.sync_service:SyncService",
        "SyncStatus": "app.features.reference.enums.sync_enums:SyncStatus",
        "University": "app.features.reference.models.tenant:University",
        "UniversitySummary": "app.features.reference.dto.reference_dto:UniversitySummary",
        "get_sync_service": (
            "app.features.reference.dependencies.reference_dependencies:get_sync_service"
        ),
        "run_periodic_sync": "app.features.reference.jobs.reference_jobs:run_periodic_sync",
    },
)
