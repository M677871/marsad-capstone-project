"""Read-only diagnostic: one attendance session's AI marks, and how "generic" each roster student's
stored faces are (2026-11-05, the false-accept investigation; docs/ML_PIPELINE.md Part 3).

    cd marsad/backend
    DATABASE_URL=... .venv/Scripts/python scripts/diagnose_false_accept.py --list
    DATABASE_URL=... .venv/Scripts/python scripts/diagnose_false_accept.py --session <uuid>
    (add --csv out.csv to also write the roster table to a file)

`--list` shows the most recent sessions that have AI marks. `--session` shows, for that session:

1. the session (course, date, status, roster size);
2. **every AI mark**: student, confidence (the best cosine similarity among the frames that
   confirmed the mark, 0-1; not a probability), review state, when;
3. **every roster student's stored faces** (the model version the roster mostly uses):
   - photos: how many embeddings they have in that version (and in other versions, never compared);
   - own agreement: the lowest similarity between two of their own photos (low = inconsistent);
   - roster hubness: the mean similarity of their photos to every OTHER roster student's photos,
     and its z-score within the roster. A student far above the others (z >= 2) has photos that
     resemble many people: a likely target for false accepts;
   - university hubness: the same against every other student of the university;
   - near others: how many other students of the university have a photo within MATCH_REVIEW
     (0.39) / MATCH_ACCEPT (0.47) of one of theirs;
   - the five closest other roster students and their best photo-pair similarity.

**It never writes.** The whole run is one READ ONLY transaction, rolled back at the end, so even a
bug cannot delete or edit a row. The URL is read from the environment and never printed. The
output names students: it is for the data's owner, not for sharing.

What to look for is in docs/ML_PIPELINE.md, Part 3 ("Reading the diagnostic").
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import sys
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.core.enums import EnrollmentStatus  # noqa: E402
from app.models import (  # noqa: E402
    Attendance,
    AttendanceSession,
    Course,
    FaceEmbedding,
    SectionEnrollment,
    Student,
)

#: The platform's defaults (backend/app/core/config/recognition.py); the environment overrides
#: them as it does for the API.
MATCH_ACCEPT = float(os.environ.get("MATCH_ACCEPT", "0.47"))
MATCH_REVIEW = float(os.environ.get("MATCH_REVIEW", "0.39"))


@dataclass
class RosterRow:
    number: str
    name: str
    ai_marked: str
    photos: int
    other_versions: int
    own_agreement: float | None
    roster_hubness: float | None
    roster_z: float | None
    university_hubness: float | None
    near_review: int
    near_accept: int
    closest: list[tuple[str, float]]


def _unit(rows: list[list[float]]) -> np.ndarray:
    matrix = np.asarray(rows, dtype=np.float64)
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


async def list_sessions(session: AsyncSession) -> list[tuple[str, ...]]:
    marks = (
        select(
            Attendance.session_id,
            func.count().label("ai_marks"),
            func.min(Attendance.confidence).label("lowest"),
            func.max(Attendance.confidence).label("highest"),
        )
        .where(Attendance.marked_by == "ai")
        .group_by(Attendance.session_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(
                AttendanceSession.id,
                AttendanceSession.session_date,
                Course.course_code,
                AttendanceSession.status,
                marks.c.ai_marks,
                marks.c.lowest,
                marks.c.highest,
            )
            .join(marks, marks.c.session_id == AttendanceSession.id)
            .join(Course, Course.id == AttendanceSession.course_id)
            .order_by(AttendanceSession.start_time.desc())
            .limit(20)
        )
    ).all()
    return [
        (str(r[0]), str(r[1]), r[2], str(r[3]), str(r[4]), f"{r[5]:.3f}", f"{r[6]:.3f}")
        for r in rows
    ]


async def describe(
    session: AsyncSession, session_id: uuid.UUID, model_version: str | None
) -> tuple[list[str], list[tuple[str, ...]], list[RosterRow]]:
    attendance = await session.get(AttendanceSession, session_id)
    if attendance is None:
        raise SystemExit(f"No attendance session {session_id}.")
    course = await session.get(Course, attendance.course_id)
    marks = (
        await session.execute(
            select(Attendance, Student)
            .join(Student, Student.id == Attendance.student_id)
            .where(Attendance.session_id == session_id)
            .order_by(Attendance.timestamp)
        )
    ).all()
    enrolled = set(
        await session.scalars(
            select(SectionEnrollment.student_id).where(
                SectionEnrollment.section_id.in_(attendance.section_ids),
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
        )
    )
    roster_ids = enrolled | {a.student_id for a, _ in marks}
    students = {
        s.id: s for s in await session.scalars(select(Student).where(Student.id.in_(roster_ids)))
    }

    rows = (
        await session.execute(
            select(FaceEmbedding.student_id, FaceEmbedding.model_version, FaceEmbedding.embedding)
            .join(Student, Student.id == FaceEmbedding.student_id)
            .where(Student.university_id == attendance.university_id)
        )
    ).all()
    if model_version is None:
        versions = Counter(v for sid, v, _ in rows if sid in roster_ids)
        model_version = versions.most_common(1)[0][0] if versions else None
    by_student: dict[uuid.UUID, list[list[float]]] = {}
    other_versions: Counter[uuid.UUID] = Counter()
    for sid, version, embedding in rows:
        if version == model_version:
            by_student.setdefault(sid, []).append(list(embedding))
        else:
            other_versions[sid] += 1

    unit = {sid: _unit(vecs) for sid, vecs in by_student.items()}
    roster_with_faces = [sid for sid in roster_ids if sid in unit]
    university_all = np.concatenate([unit[s] for s in unit]) if unit else np.zeros((0, 512))
    owner_all = np.concatenate([[s] * len(unit[s]) for s in unit]) if unit else np.asarray([])

    hub: dict[uuid.UUID, float] = {}
    closest: dict[uuid.UUID, list[tuple[str, float]]] = {}
    for sid in roster_with_faces:
        others = [o for o in roster_with_faces if o != sid]
        if not others:
            continue
        sims = {o: unit[sid] @ unit[o].T for o in others}
        hub[sid] = float(np.mean(np.concatenate([m.ravel() for m in sims.values()])))
        best = sorted(((float(m.max()), o) for o, m in sims.items()), reverse=True)[:5]
        closest[sid] = [(f"{students[o].student_number} {students[o].name}", s) for s, o in best]
    values = np.asarray(list(hub.values())) if hub else np.asarray([0.0])
    mean, spread = float(values.mean()), float(values.std()) or 1.0

    ai = {a.student_id: a for a, _ in marks if a.marked_by == "ai"}
    out: list[RosterRow] = []
    for sid in sorted(roster_ids, key=lambda s: (s not in ai, students[s].name)):
        student = students[sid]
        vecs = unit.get(sid)
        agreement = None
        uni_hub = None
        near_review = near_accept = 0
        if vecs is not None:
            if len(vecs) > 1:
                pair = vecs @ vecs.T
                agreement = float(pair[np.triu_indices(len(vecs), 1)].min())
            others = owner_all != sid
            if others.any():
                sims = vecs @ university_all[others].T
                uni_hub = float(sims.mean())
                best_per_other: dict[object, float] = {}
                for owner, score in zip(owner_all[others], sims.max(axis=0), strict=True):
                    best_per_other[owner] = max(best_per_other.get(owner, -1.0), float(score))
                near_review = sum(1 for s in best_per_other.values() if s >= MATCH_REVIEW)
                near_accept = sum(1 for s in best_per_other.values() if s >= MATCH_ACCEPT)
        mark = ai.get(sid)
        out.append(
            RosterRow(
                number=student.student_number,
                name=student.name,
                ai_marked=f"{mark.confidence:.3f} {mark.review_status.value}" if mark else "",
                photos=len(vecs) if vecs is not None else 0,
                other_versions=other_versions.get(sid, 0),
                own_agreement=agreement,
                roster_hubness=hub.get(sid),
                roster_z=(hub[sid] - mean) / spread if sid in hub else None,
                university_hubness=uni_hub,
                near_review=near_review,
                near_accept=near_accept,
                closest=closest.get(sid, []),
            )
        )

    header = [
        f"Session {session_id}: {course.course_code if course else '?'} "
        f"{course.course_name if course else ''}, {attendance.session_date}, status "
        f"{attendance.status.value}, {attendance.start_time:%H:%M}-{attendance.end_time:%H:%M} UTC",
        f"Roster {len(enrolled)} enrolled now ({len(roster_ids)} including anyone with a record); "
        f"{len(roster_with_faces)} with stored faces in model version "
        f"{(model_version or 'none')[:12]}; {len(ai)} AI mark(s).",
    ]
    mark_rows: list[tuple[str, ...]] = [
        (
            str(s.student_number),
            str(s.name),
            str(a.status.value),
            f"{a.confidence:.3f}" if a.confidence is not None else "-",
            str(a.review_status.value),
            "ai" if a.marked_by == "ai" else "instructor",
            f"{a.timestamp:%Y-%m-%d %H:%M:%S} UTC",
        )
        for a, s in marks
    ]
    return header, mark_rows, out


def render(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    widths = [max(len(str(r[i])) for r in [header, *rows]) for i in range(len(header))]
    lines = [
        " | ".join(str(c).ljust(w) for c, w in zip(r, widths, strict=True)) for r in [header, *rows]
    ]
    return "\n".join([lines[0], "-+-".join("-" * w for w in widths), *lines[1:]])


def fmt(value: float | None, digits: int = 3) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


async def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--list", action="store_true", help="recent sessions with AI marks")
    parser.add_argument("--session", type=uuid.UUID, help="the attendance session to describe")
    parser.add_argument(
        "--model-version", help="default: the version most of the roster's faces use"
    )
    parser.add_argument("--csv", type=Path, help="also write the roster table to this CSV file")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print(
            "Set DATABASE_URL (it is read from the environment and never printed).", file=sys.stderr
        )
        return 2
    if not args.list and args.session is None:
        parser.error("give --list or --session <uuid>")

    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            readonly = await connection.execution_options(postgresql_readonly=True)
            async with AsyncSession(bind=readonly) as session:
                if args.list:
                    listed = await list_sessions(session)
                else:
                    header, mark_rows, roster = await describe(
                        session, args.session, args.model_version
                    )
                await session.rollback()
    finally:
        await engine.dispose()

    if args.list:
        print(
            render(("session", "date", "course", "status", "AI marks", "lowest", "highest"), listed)
        )
        print("\nNothing was changed.")
        return 0

    print("\n".join(header))
    print("\nEvery record of the session, by time:")
    print(
        render(("number", "name", "status", "confidence", "review", "marked by", "when"), mark_rows)
    )
    print(
        "\nRoster faces (similarities are cosine, 0-1; "
        f"MATCH_REVIEW {MATCH_REVIEW}, MATCH_ACCEPT {MATCH_ACCEPT}):"
    )
    print(
        render(
            (
                "number",
                "name",
                "AI mark",
                "photos",
                "other versions",
                "own agreement",
                "roster hubness",
                "z",
                "university hubness",
                f"near >= {MATCH_REVIEW}",
                f"near >= {MATCH_ACCEPT}",
                "closest roster student (best photo pair)",
            ),
            [
                (
                    r.number,
                    r.name,
                    r.ai_marked,
                    str(r.photos),
                    str(r.other_versions),
                    fmt(r.own_agreement),
                    fmt(r.roster_hubness),
                    fmt(r.roster_z, 2),
                    fmt(r.university_hubness),
                    str(r.near_review),
                    str(r.near_accept),
                    f"{r.closest[0][0]} {r.closest[0][1]:.3f}" if r.closest else "-",
                )
                for r in roster
            ],
        )
    )
    print("\nFive closest roster students of each AI-marked or z >= 2 student:")
    for r in roster:
        if r.ai_marked or (r.roster_z is not None and r.roster_z >= 2):
            close = "; ".join(f"{who} {score:.3f}" for who, score in r.closest)
            print(f"  {r.number} {r.name}: {close or '-'}")
    print("\nNothing was changed.")
    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "student_number",
                    "name",
                    "ai_mark",
                    "photos",
                    "other_versions",
                    "own_agreement",
                    "roster_hubness",
                    "roster_z",
                    "university_hubness",
                    "near_review",
                    "near_accept",
                    "closest_five",
                ]
            )
            for r in roster:
                writer.writerow(
                    [
                        r.number,
                        r.name,
                        r.ai_marked,
                        r.photos,
                        r.other_versions,
                        fmt(r.own_agreement, 4),
                        fmt(r.roster_hubness, 4),
                        fmt(r.roster_z, 3),
                        fmt(r.university_hubness, 4),
                        r.near_review,
                        r.near_accept,
                        "; ".join(f"{w} {s:.4f}" for w, s in r.closest),
                    ]
                )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
