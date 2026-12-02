from app.features.reference.models.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
    SectionSchedule,
    Semester,
)
from app.features.reference.models.people import Instructor, Student
from app.features.reference.models.tenant import University

__all__ = [
    "Course",
    "CourseSection",
    "Instructor",
    "InstructorAssignment",
    "SectionEnrollment",
    "SectionSchedule",
    "Semester",
    "Student",
    "University",
]
