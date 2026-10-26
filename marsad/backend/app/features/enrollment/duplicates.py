"""One face, one identity at enrollment (ARCHITECTURE.md §5.9).

Before a student's new vectors are saved — in the same transaction as the save, holding the
university's enrollment lock — each new photo is compared with every *other* student of the same
university enrolled under the same model, and the closest are sorted into tiers
(`mrsad_ml.duplicate_tier`, with the platform's own thresholds):

1. `same_photo` — the identical file (its SHA-256 is already stored for another student) or a
   similarity at or above DUPLICATE_SAME_IMAGE_SIMILARITY. Refused; nothing overrides it.
2. `likely_same_person` — at or above MATCH_ACCEPT, the score at which attendance itself treats
   two faces as one person. Refused, unless the director confirms the two are different people
   (twins) with a written reason; that creates a `ConfirmedDistinctPair`.
3. `possible_match` — at or above MATCH_REVIEW. Allowed once the director confirms "this is a
   different person".

A pair already confirmed distinct is not asked about again, except in tier 1. The student being
enrolled is never compared with themselves, so re-enrolling is never flagged. Students of another
university, and vectors of another model, are never compared at all.

The decision is a suggestion to a human: every refusal says who matched (when the director may
see that student) and what to do next, and every refusal, confirmation and override is written to
`manual_override_log` — the students, the similarity, the reason; never a vector or an image.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from mrsad_ml import TIER_ORDER, DuplicateThresholds, DuplicateTier, duplicate_tier, most_severe
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog
from app.core.config import Settings
from app.core.errors import APIError
from app.core.identity.access import can_view_student
from app.core.identity.principal import Principal
from app.core.reference.people import Student
from app.features.enrollment import recognition
from app.features.enrollment.models import ConfirmedDistinctPair, FacePhotoHash

#: pg_advisory_xact_lock(namespace, key): the namespace ("MRSD") keeps these locks apart from any
#: other advisory lock a future feature might take.
ENROLLMENT_LOCK_NAMESPACE = 0x4D525344
#: A written reason is required for a twin override, and kept to something a person writes.
MAX_REASON_LENGTH = 500

#: Audit `action_type`s.
BLOCKED = "face_enrollment_blocked"
POSSIBLE_MATCH_CONFIRMED = "face_enrollment_possible_match_confirmed"
DISTINCT_CONFIRMED = "face_enrollment_distinct_confirmed"


def photo_sha256(payload: bytes) -> str:
    """The SHA-256 of a photo's file bytes. A fingerprint of the file, never the image."""
    return hashlib.sha256(payload).hexdigest()


def thresholds_from(settings: Settings) -> DuplicateThresholds:
    """The tiers' thresholds: DUPLICATE_* where set, otherwise the matcher's own."""
    return DuplicateThresholds(
        same_image=settings.duplicate_same_image_similarity,
        accept=(
            settings.match_accept
            if settings.duplicate_likely_similarity is None
            else settings.duplicate_likely_similarity
        ),
        review=(
            settings.match_review
            if settings.duplicate_possible_similarity is None
            else settings.duplicate_possible_similarity
        ),
    )


async def lock_enrollments(session: AsyncSession, university_id: uuid.UUID) -> None:
    """Serialise the duplicate check and the save per university.

    A transaction-scoped advisory lock: two directors enrolling the same face at the same moment
    queue here, so the second one's check sees the first one's saved rows. Released by the
    commit or rollback that ends the transaction. The unique (university, SHA-256) constraint on
    `face_photo_hashes` stays as the last safety net.
    """
    key = int.from_bytes(university_id.bytes[:4], "big", signed=True)
    await session.execute(select(func.pg_advisory_xact_lock(ENROLLMENT_LOCK_NAMESPACE, key)))


@dataclass(frozen=True)
class DuplicateMatch:
    """Another student whose face is close to the new photos."""

    student_id: uuid.UUID
    #: The best similarity between any new photo and any of their photos (1.0 for the same file
    #: when their vectors belong to another model and cannot be compared).
    similarity: float
    tier: DuplicateTier
    #: One of the new files is byte-for-byte one of theirs.
    same_file: bool
    #: Which of the new photos (0-based) matched them at or above MATCH_REVIEW, or as files.
    photos: tuple[int, ...]


async def find_duplicates(
    session: AsyncSession,
    *,
    university_id: uuid.UUID,
    student_id: uuid.UUID,
    model_version: str,
    vectors: Sequence[Sequence[float]],
    hashes: Sequence[str],
    thresholds: DuplicateThresholds,
) -> list[DuplicateMatch]:
    """Every other student of this university at tier 3 or above, most severe first."""
    same_file: dict[uuid.UUID, set[int]] = {}
    if hashes:
        rows = await session.execute(
            select(FacePhotoHash.student_id, FacePhotoHash.sha256).where(
                FacePhotoHash.university_id == university_id,
                FacePhotoHash.sha256.in_(set(hashes)),
                FacePhotoHash.student_id != student_id,
            )
        )
        for other, sha256 in rows.all():
            same_file.setdefault(other, set()).update(
                index for index, value in enumerate(hashes) if value == sha256
            )

    best: dict[uuid.UUID, float] = {}
    photos: dict[uuid.UUID, set[int]] = {}
    for index, vector in enumerate(vectors):
        # The recognition search itself: each student's best photo, any status, nobody below
        # MATCH_REVIEW, the student being enrolled left out.
        for candidate in await recognition.best_per_student(
            session,
            university_id=university_id,
            model_version=model_version,
            embedding=vector,
            limit=None,
            exclude_student_id=student_id,
            include_inactive=True,
            min_similarity=thresholds.review,
        ):
            best[candidate.student_id] = max(
                best.get(candidate.student_id, -1.0), candidate.similarity
            )
            photos.setdefault(candidate.student_id, set()).add(index)

    matches = []
    for other in set(best) | set(same_file):
        similarity = best.get(other, 1.0)
        tier = duplicate_tier(similarity, thresholds, same_file=other in same_file)
        if tier == "none":
            continue
        matches.append(
            DuplicateMatch(
                student_id=other,
                similarity=similarity,
                tier=tier,
                same_file=other in same_file,
                photos=tuple(sorted(photos.get(other, set()) | same_file.get(other, set()))),
            )
        )
    return sorted(matches, key=lambda m: (TIER_ORDER.index(m.tier), m.similarity), reverse=True)


@dataclass
class Resolution:
    """What the check decided to let through, and the records that go with the save."""

    pairs: list[ConfirmedDistinctPair] = field(default_factory=list)
    audit: list[ManualOverrideLog] = field(default_factory=list)


async def resolve(
    session: AsyncSession,
    *,
    principal: Principal | None,
    student: Student,
    matches: Sequence[DuplicateMatch],
    confirm_possible_match: bool,
    confirm_distinct_from: Sequence[uuid.UUID],
    distinct_reason: str | None,
) -> Resolution:
    """Apply the tiers and the director's confirmations. Raises the refusal, or returns what to
    save with the enrollment (confirmed pairs, audit rows) in the same transaction."""
    resolution = Resolution()
    if not matches:
        return resolution

    already = await recognition.confirmed_distinct_from(session, student.id)
    same_photo = [m for m in matches if m.tier == "same_photo"]
    likely = [m for m in matches if m.tier == "likely_same_person" and m.student_id not in already]
    possible = [m for m in matches if m.tier == "possible_match" and m.student_id not in already]

    if same_photo:
        await _refuse(session, principal, student, same_photo, tier="same_photo")

    if likely:
        requested = set(confirm_distinct_from)
        reason = (distinct_reason or "").strip()
        uncovered = [m for m in likely if m.student_id not in requested]
        if uncovered:
            await _refuse(session, principal, student, likely, tier="likely_same_person")
        if not reason:
            raise APIError(
                422,
                "distinct_reason_required",
                "Say why these are different people (for example: identical twins, checked "
                "against their ID cards).",
            )
        if len(reason) > MAX_REASON_LENGTH:
            raise APIError(
                422,
                "distinct_reason_too_long",
                f"Keep the reason under {MAX_REASON_LENGTH} characters.",
            )
        if principal is None or not all(
            [await can_view_student(session, principal, m.student_id) for m in likely]
        ):
            # Nobody may confirm a pair involving a student they cannot see.
            await _refuse(session, principal, student, likely, tier="likely_same_person")
        for match in likely:
            a, b = recognition.canonical_pair(student.id, match.student_id)
            resolution.pairs.append(
                ConfirmedDistinctPair(
                    university_id=student.university_id,
                    student_a_id=a,
                    student_b_id=b,
                    confirmed_by=principal.sis_user_id if principal else "unknown",
                    reason=reason,
                    similarity=match.similarity,
                )
            )
            resolution.audit.append(
                _audit(principal, student, DISTINCT_CONFIRMED, [match], reason=reason)
            )

    if possible:
        if not confirm_possible_match:
            raise _possible_match_error(
                await _visible_matches(session, principal, possible),
                hidden=await _hidden_count(session, principal, possible),
            )
        resolution.audit.append(_audit(principal, student, POSSIBLE_MATCH_CONFIRMED, possible))
    return resolution


# -- refusals ---------------------------------------------------------------------------------


async def _refuse(
    session: AsyncSession,
    principal: Principal | None,
    student: Student,
    matches: Sequence[DuplicateMatch],
    *,
    tier: DuplicateTier,
) -> None:
    """Record the blocked attempt, commit that record on its own, and refuse.

    Nothing of the enrollment has been written at this point, so the commit holds only the audit
    row (and releases the enrollment lock).
    """
    visible = await _visible_matches(session, principal, matches)
    hidden = await _hidden_count(session, principal, matches)
    session.add(_audit(principal, student, BLOCKED, matches, tier=tier))
    await session.commit()

    if tier == "same_photo":
        message = (
            "This photo is already enrolled for another student. A photograph can stand for one "
            "student only: use a different photo of this student."
        )
    else:
        message = (
            "These photos look like a student who is already enrolled. If they are different "
            "people (identical twins, for example), confirm it with a reason; otherwise this is "
            "the same person and should not be enrolled twice."
        )
    if hidden and not visible:
        message = "This face is already enrolled for another student."
    raise APIError(
        409,
        "duplicate_face",
        message,
        details={
            "tier": tier,
            "matches": visible,
            "hidden_matches": hidden,
            "can_confirm_distinct": tier == "likely_same_person" and hidden == 0,
            "can_confirm_possible_match": False,
        },
    )


def _possible_match_error(visible: list[dict[str, Any]], *, hidden: int) -> APIError:
    return APIError(
        409,
        "possible_duplicate_face",
        "These photos look somewhat like a student who is already enrolled. Confirm that this "
        "is a different person to enroll them.",
        details={
            "tier": "possible_match",
            "matches": visible,
            "hidden_matches": hidden,
            "can_confirm_distinct": False,
            "can_confirm_possible_match": True,
        },
    )


async def _visible_matches(
    session: AsyncSession, principal: Principal | None, matches: Sequence[DuplicateMatch]
) -> list[dict[str, Any]]:
    """Who matched, for the students this director may already see — nothing else of them."""
    if principal is None:
        return []
    shown = [m for m in matches if await can_view_student(session, principal, m.student_id)]
    if not shown:
        return []
    names = {
        row.id: row
        for row in await session.scalars(
            select(Student).where(Student.id.in_([m.student_id for m in shown]))
        )
    }
    return [
        {
            "student_id": str(m.student_id),
            "name": names[m.student_id].name,
            "student_number": names[m.student_id].student_number,
            "similarity": round(m.similarity, 3),
            "tier": m.tier,
            "same_file": m.same_file,
            "photos": list(m.photos),
        }
        for m in shown
    ]


async def _hidden_count(
    session: AsyncSession, principal: Principal | None, matches: Sequence[DuplicateMatch]
) -> int:
    if principal is None:
        return len(matches)
    return len([m for m in matches if not await can_view_student(session, principal, m.student_id)])


def _audit(
    principal: Principal | None,
    student: Student,
    action: str,
    matches: Sequence[DuplicateMatch],
    *,
    tier: DuplicateTier | None = None,
    reason: str | None = None,
) -> ManualOverrideLog:
    """One audit row: who, which student, who they matched and how closely. Never a vector."""
    return ManualOverrideLog(
        performed_by=principal.sis_user_id if principal else "unknown",
        performed_by_role=principal.role.value if principal else "unknown",
        action_type=action,
        target_record_id=str(student.id),
        reason=reason,
        details={
            "student_id": str(student.id),
            "tier": tier or most_severe(m.tier for m in matches),
            "matches": [
                {
                    "student_id": str(m.student_id),
                    "similarity": round(m.similarity, 4),
                    "tier": m.tier,
                    "same_file": m.same_file,
                }
                for m in matches
            ],
        },
    )
