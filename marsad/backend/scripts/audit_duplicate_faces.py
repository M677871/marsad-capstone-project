"""Read-only audit: students already enrolled whose faces fall in the duplicate tiers.

    cd marsad/backend
    DATABASE_URL=... .venv/Scripts/python scripts/audit_duplicate_faces.py [--csv out.csv]

The duplicate check (ARCHITECTURE.md §5.9) guards new enrollments. Enrollments made before it
existed were never checked, so this lists, per university and model version, every pair of
different students whose closest stored photos are at tier 3 or above — the same search and the
same tiers the check uses — with the similarity and whether a director already confirmed the two
are different people. A director reviews the list; nothing here decides anything.

**It never writes.** The whole run is one READ ONLY transaction, rolled back at the end, so even a
bug cannot delete, merge or edit a row. Point DATABASE_URL at a copy of the data, not production,
and tell the data's owner before running it on real data: the output names students. The URL is
read from the environment and never printed.

Thresholds default to the platform's calibrated ones (MATCH_ACCEPT, MATCH_REVIEW,
DUPLICATE_SAME_IMAGE_SIMILARITY from mrsad_ml's config); the same environment variables override
them, as they do for the API.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from mrsad_ml import (  # noqa: E402
    DuplicateConfig,
    DuplicateThresholds,
    MatchingConfig,
    duplicate_tier,
)
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.features.enrollment.recognition import best_per_student  # noqa: E402
from app.models import ConfirmedDistinctPair, FaceEmbedding, Student, University  # noqa: E402


@dataclass(frozen=True)
class Who:
    """What the table shows of a student, copied out before the read-only transaction ends."""

    student_number: str
    name: str


@dataclass
class Pair:
    university: str
    model_version: str
    first: Who
    second: Who
    similarity: float
    tier: str
    confirmed_distinct: bool


def thresholds() -> DuplicateThresholds:
    """The enrollment check's own tiers: DUPLICATE_* where set, else MATCH_ACCEPT/MATCH_REVIEW."""
    matching, duplicate = MatchingConfig(), DuplicateConfig()
    accept = os.environ.get("MATCH_ACCEPT", matching.accept)
    review = os.environ.get("MATCH_REVIEW", matching.review)
    return DuplicateThresholds(
        same_image=float(
            os.environ.get("DUPLICATE_SAME_IMAGE_SIMILARITY", duplicate.same_image_similarity)
        ),
        accept=float(os.environ.get("DUPLICATE_LIKELY_SIMILARITY", accept)),
        review=float(os.environ.get("DUPLICATE_POSSIBLE_SIMILARITY", review)),
    )


async def find_pairs(session: AsyncSession, limits: DuplicateThresholds) -> list[Pair]:
    confirmed = {
        (row.student_a_id, row.student_b_id)
        for row in await session.scalars(select(ConfirmedDistinctPair))
    }
    pairs: dict[tuple[uuid.UUID, uuid.UUID, str], float] = {}
    universities: dict[uuid.UUID, str] = {
        u.id: u.sis_university_id for u in await session.scalars(select(University))
    }
    # Every student with a stored face, active or not, loaded once.
    students: dict[uuid.UUID, Student] = {
        s.id: s
        for s in await session.scalars(
            select(Student).where(Student.id.in_(select(FaceEmbedding.student_id)))
        )
    }
    rows = (
        await session.execute(
            select(
                FaceEmbedding.student_id, FaceEmbedding.model_version, FaceEmbedding.embedding
            ).order_by(FaceEmbedding.student_id)
        )
    ).all()
    for student_id, model_version, embedding in rows:
        owner = students[student_id]
        for candidate in await best_per_student(
            session,
            university_id=owner.university_id,
            model_version=model_version,
            embedding=list(embedding),
            limit=None,
            exclude_student_id=student_id,
            include_inactive=True,
            min_similarity=limits.review,
        ):
            low, high = sorted([student_id, candidate.student_id])
            key = (low, high, model_version)
            pairs[key] = max(pairs.get(key, -1.0), candidate.similarity)

    found = []
    for (low, high, model_version), similarity in pairs.items():
        found.append(
            Pair(
                university=universities[students[low].university_id],
                model_version=model_version,
                first=Who(students[low].student_number, students[low].name),
                second=Who(students[high].student_number, students[high].name),
                similarity=similarity,
                tier=duplicate_tier(similarity, limits),
                confirmed_distinct=(low, high) in confirmed,
            )
        )
    order = {"same_photo": 0, "likely_same_person": 1, "possible_match": 2}
    return sorted(found, key=lambda p: (p.university, order[p.tier], -p.similarity))


def table(pairs: list[Pair]) -> str:
    header = ("university", "tier", "similarity", "student", "and student", "confirmed distinct")
    lines = [
        (
            p.university,
            p.tier,
            f"{p.similarity:.3f}",
            f"{p.first.student_number} {p.first.name}",
            f"{p.second.student_number} {p.second.name}",
            "yes" if p.confirmed_distinct else "no",
        )
        for p in pairs
    ]
    widths = [max(len(str(row[i])) for row in [header, *lines]) for i in range(len(header))]
    render = [
        " | ".join(str(cell).ljust(w) for cell, w in zip(row, widths, strict=True))
        for row in [header, *lines]
    ]
    return "\n".join([render[0], "-+-".join("-" * w for w in widths), *render[1:]])


async def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--csv", type=Path, help="also write the pairs to this CSV file")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print(
            "Set DATABASE_URL (it is read from the environment and never printed).", file=sys.stderr
        )
        return 2

    limits = thresholds()
    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            readonly = await connection.execution_options(postgresql_readonly=True)
            async with AsyncSession(bind=readonly) as session:
                pairs = await find_pairs(session, limits)
                await session.rollback()
    finally:
        await engine.dispose()

    print(
        f"Thresholds: same photo >= {limits.same_image}, likely same person >= {limits.accept}, "
        f"possible match >= {limits.review} (cosine similarity, each student's closest photos)."
    )
    print(f"{len(pairs)} pair(s) to review. Nothing was changed.\n")
    if pairs:
        print(table(pairs))
    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "university",
                    "model_version",
                    "tier",
                    "similarity",
                    "student_a_number",
                    "student_a_name",
                    "student_b_number",
                    "student_b_name",
                    "confirmed_distinct",
                ]
            )
            for p in pairs:
                writer.writerow(
                    [
                        p.university,
                        p.model_version,
                        p.tier,
                        f"{p.similarity:.4f}",
                        p.first.student_number,
                        p.first.name,
                        p.second.student_number,
                        p.second.name,
                        p.confirmed_distinct,
                    ]
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
