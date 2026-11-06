"""Per-session live state for attendance (plan §9.2).

The inference workers are stateless — they turn bytes into vectors and nothing else. Everything
that has to remember something across frames lives here, in the API process:

* the `AttendanceTracker` (who is partway to K confirmations, who is already marked);
* the roster and each student's own section, so a mark lands under the right one;
* the suggestions an instructor has not answered yet.

This state is deliberately **not** persisted. Losing it to a restart costs a few seconds of
re-counting while the students are still sitting there; persisting it would mean writing
half-formed AI guesses to the database, which is precisely what D3 says not to do.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from mrsad_ml import AttendanceTracker, Thresholds


@dataclass
class Suggestion:
    """A borderline match waiting for a human. Never becomes attendance on its own."""

    student_id: uuid.UUID
    name: str
    similarity: float
    first_seen: datetime
    last_seen: datetime
    sightings: int = 1
    #: Set when the face was this student's confirmed twin's too, too close to tell apart
    #: (TWIN_REVIEW_MARGIN): the instructor is shown both and decides.
    twin: TwinCandidate | None = None


@dataclass
class TwinCandidate:
    """The other student of a confirmed-distinct pair, as the runner-up for one face."""

    student_id: uuid.UUID
    name: str
    similarity: float


@dataclass
class LiveSession:
    session_id: uuid.UUID
    university_id: uuid.UUID
    section_ids: frozenset[uuid.UUID]
    tracker: AttendanceTracker
    #: student_id -> the section they are enrolled in for THIS session (spec §4.4).
    sections_by_student: dict[uuid.UUID, uuid.UUID]
    names: dict[uuid.UUID, str]
    suggestions: dict[uuid.UUID, Suggestion] = field(default_factory=dict)
    #: Students whose suggestion the instructor dismissed in this session
    #: (SUGGESTION_DISMISS_FOR_SESSION): the camera does not suggest them again.
    dismissed: set[uuid.UUID] = field(default_factory=set)
    cameras: int = 0
    frames_processed: int = 0
    faces_seen: int = 0

    def roster_ids(self) -> list[uuid.UUID]:
        return list(self.sections_by_student)

    def note_suggestion(
        self,
        student_id: uuid.UUID,
        similarity: float,
        now: datetime,
        *,
        twin: tuple[uuid.UUID, float] | None = None,
    ) -> Suggestion:
        twin_candidate = (
            TwinCandidate(twin[0], self.names.get(twin[0], "unknown"), twin[1]) if twin else None
        )
        existing = self.suggestions.get(student_id)
        if existing is None:
            suggestion = Suggestion(
                student_id=student_id,
                name=self.names.get(student_id, "unknown"),
                similarity=similarity,
                first_seen=now,
                last_seen=now,
                twin=twin_candidate,
            )
            self.suggestions[student_id] = suggestion
            return suggestion
        existing.last_seen = now
        existing.sightings += 1
        # Keep the strongest look at this person: it is what the instructor is shown.
        existing.similarity = max(existing.similarity, similarity)
        if twin_candidate is not None:
            existing.twin = twin_candidate
        return existing

    def resolve_suggestion(self, student_id: uuid.UUID) -> None:
        self.suggestions.pop(student_id, None)


class LiveSessionRegistry:
    """Every attendance session currently taking frames, keyed by session id."""

    def __init__(self) -> None:
        self._sessions: dict[uuid.UUID, LiveSession] = {}

    def get(self, session_id: uuid.UUID) -> LiveSession | None:
        return self._sessions.get(session_id)

    def open(
        self,
        *,
        session_id: uuid.UUID,
        university_id: uuid.UUID,
        section_ids: frozenset[uuid.UUID],
        sections_by_student: dict[uuid.UUID, uuid.UUID],
        names: dict[uuid.UUID, str],
        already_present: set[uuid.UUID],
        thresholds: Thresholds,
        confirm_k: int,
        window_seconds: float,
    ) -> LiveSession:
        live = self._sessions.get(session_id)
        if live is not None:
            # Reopened (a second camera, or a page reload): keep the counts already accumulated.
            live.sections_by_student = sections_by_student
            live.names = names
            return live
        live = LiveSession(
            session_id=session_id,
            university_id=university_id,
            section_ids=section_ids,
            tracker=AttendanceTracker(
                thresholds,
                confirm_k=confirm_k,
                window_seconds=window_seconds,
                already_present=already_present,
            ),
            sections_by_student=sections_by_student,
            names=names,
        )
        self._sessions[session_id] = live
        return live

    def close(self, session_id: uuid.UUID) -> None:
        self._sessions.pop(session_id, None)

    def __len__(self) -> int:
        return len(self._sessions)
