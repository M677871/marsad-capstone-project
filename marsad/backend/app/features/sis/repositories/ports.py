from typing import Protocol

from app.features.sis.dto.sis_contract_dto import (
    SISAssignedSection,
    SISCourse,
    SISInstructor,
    SISScheduleEntry,
    SISSection,
    SISSemester,
    SISStudent,
    SISUniversity,
)


class SISDirectory(Protocol):
    """The spec §3.5 reads: a university and the reference data Marsad mirrors from it."""

    async def get_university(self, university_id: str) -> SISUniversity: ...

    async def list_semesters(self, university_id: str) -> list[SISSemester]: ...

    async def list_students(self, university_id: str) -> list[SISStudent]: ...

    async def list_instructors(self, university_id: str) -> list[SISInstructor]: ...

    async def list_courses(self, university_id: str) -> list[SISCourse]: ...

    async def list_sections(self, course_id: str) -> list[SISSection]: ...

    async def get_schedule(self, section_id: str) -> list[SISScheduleEntry]: ...

    async def get_roster(self, section_id: str) -> list[str]: ...

    async def list_assigned_sections(self, instructor_id: str) -> list[SISAssignedSection]: ...


class SISRosterWriter(Protocol):
    """The ONLY write Marsad makes to the SIS: dropping a student after an instructor's Yes."""

    async def drop_enrollment(
        self, section_id: str, student_id: str, *, acting_user_token: str
    ) -> None: ...
