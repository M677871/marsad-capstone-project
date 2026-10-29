"""Per-exam live state: seat zones, trackers, and what is currently being watched (D1).

One entry per running exam, held in the API process. Each *camera* gets its own seat map and
person tracker, because a seat zone is a position in one camera's frame — two cameras looking at
the same room legitimately disagree about where a student is. The `ProctoringWatcher` is shared
across cameras for the exam, which is what merges duplicate sightings: a phone seen by both the
front and back camera is one condition about one student, not two.

Not persisted, for the same reason as live attendance: half-observed conditions are not
evidence. A restart loses them and re-observes within seconds.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from mrsad_ml import Durations, PersonTracker, ProctoringWatcher, SeatMap


@dataclass
class CameraView:
    """One camera's view of the room."""

    camera_id: str
    label: str
    seats: SeatMap
    tracker: PersonTracker
    frames: int = 0


@dataclass
class LiveExam:
    exam_id: uuid.UUID
    university_id: uuid.UUID
    section_ids: frozenset[uuid.UUID]
    watcher: ProctoringWatcher
    #: student_id -> their own section, so an absence notice reaches the right instructor.
    sections_by_student: dict[uuid.UUID, uuid.UUID]
    names: dict[uuid.UUID, str]
    #: Students already recognised, so the pipeline stops searching for them during monitoring.
    recognised: set[uuid.UUID] = field(default_factory=set)
    cameras: dict[str, CameraView] = field(default_factory=dict)
    frames_processed: int = 0
    faces_seen: int = 0
    people_seen: int = 0

    def view(self, camera_id: str, label: str = "") -> CameraView:
        view = self.cameras.get(camera_id)
        if view is None:
            view = CameraView(
                camera_id=camera_id,
                label=label or camera_id,
                seats=SeatMap(camera_id=camera_id),
                tracker=PersonTracker(),
            )
            self.cameras[camera_id] = view
        return view

    def roster_ids(self) -> list[uuid.UUID]:
        return list(self.sections_by_student)

    def unrecognised(self) -> list[uuid.UUID]:
        """Who the pipeline still needs to look for.

        During the grace window this shrinks as people arrive, which keeps the pgvector search
        over a roster that only gets smaller as the room fills.
        """
        return [sid for sid in self.sections_by_student if sid not in self.recognised]


class LiveExamRegistry:
    def __init__(self) -> None:
        self._exams: dict[uuid.UUID, LiveExam] = {}

    def get(self, exam_id: uuid.UUID) -> LiveExam | None:
        return self._exams.get(exam_id)

    def open(
        self,
        *,
        exam_id: uuid.UUID,
        university_id: uuid.UUID,
        section_ids: frozenset[uuid.UUID],
        sections_by_student: dict[uuid.UUID, uuid.UUID],
        names: dict[uuid.UUID, str],
        recognised: set[uuid.UUID],
        durations: Durations,
    ) -> LiveExam:
        live = self._exams.get(exam_id)
        if live is not None:
            live.sections_by_student = sections_by_student
            live.names = names
            return live
        live = LiveExam(
            exam_id=exam_id,
            university_id=university_id,
            section_ids=section_ids,
            watcher=ProctoringWatcher(durations),
            sections_by_student=sections_by_student,
            names=names,
            recognised=set(recognised),
        )
        self._exams[exam_id] = live
        return live

    def close(self, exam_id: uuid.UUID) -> LiveExam | None:
        return self._exams.pop(exam_id, None)

    def __len__(self) -> int:
        return len(self._exams)
