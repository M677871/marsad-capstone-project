"""What business logic needs from the SIS, as small interfaces (docs/ARCHITECTURE_REFACTOR.md
D1, I1).

`app.core.sis_client.SISClient` remains the only code that talks to the SIS (root CLAUDE.md,
invariant 1). It satisfies each Protocol here structurally: nothing subclasses or registers
anything. Code that needs one capability depends on that capability rather than on the whole
HTTP client, and can therefore be exercised without HTTP.

The third interface the plan named, the identity reads (`get_public_key`, `get_userinfo`), is
deliberately absent: its only consumer is `core/auth.py`, which is not edited during the refactor
(Amendment 1). An interface with no consumer would be a manufactured abstraction.
"""

from typing import Protocol

from app.core.sis_client.client import (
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
    """The spec §3.5 reads: a university and the reference data Mrsad mirrors from it."""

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
    """The ONLY write Mrsad makes to the SIS: dropping a student after an instructor's Yes.

    An implementation raises `SISError` when the SIS does not accept the drop. The caller
    (`drop_decisions.decide_yes`) relies on exactly that to change nothing locally.
    """

    async def drop_enrollment(
        self, section_id: str, student_id: str, *, acting_user_token: str
    ) -> None: ...
