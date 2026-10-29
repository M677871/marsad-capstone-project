"""The shared tables the SIS sync fills: universities, people, courses, sections, schedules."""

from app.core.reference.models.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
    SectionSchedule,
    Semester,
)
from app.core.reference.models.people import Instructor, Student
from app.core.reference.models.tenant import University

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
