"""Settings groups: face recognition and enrollment."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class RecognitionSettings(BaseSettings):
    """Face recognition: the model, MTCNN, the matching thresholds, duplicates and twins."""

    # --- Face recognition (Phase 5) ---------------------------------------------------------
    # The checkpoint is gitignored, so this path is empty in a fresh clone and the ML endpoints
    # answer 503 with the reason rather than pretending to work.
    # Only needed when face_checkpoint_source is "finetuned"; "vggface2" reads torch's hub cache.
    face_checkpoint_path: Path | None = None
    # D-ML-7, decided by the team after the Phase 5 aligned evaluation: stock VGGFace2 beat the
    # fine-tuned checkpoint on every measure (93.4% vs 53.3% of genuine faces recognised at a
    # strict false-accept rate). Changing this invalidates every stored embedding — see
    # docs/ML_EVALUATION.md and the re-enrollment rule in marsad/CLAUDE.md.
    face_checkpoint_source: Literal["finetuned", "vggface2"] = "vggface2"
    inference_workers: int = Field(default=1, ge=1)
    inference_torch_threads: int = Field(default=2, ge=0)  # 0 = let torch decide
    inference_timeout_seconds: float = Field(default=120.0, gt=0)
    # Load the models at startup so a bad checkpoint is discovered then, not on first use.
    inference_warmup: bool = True
    # Hand a batch of several faces (a live frame with several people) to the embedder in the
    # channels-last layout: faster on CPU, float rounding only (docs/ML_PIPELINE.md, R-SPEED). One
    # face, so every enrollment photo, keeps the default layout: stored vectors are unchanged.
    inference_multi_face_channels_last: bool = True

    # MTCNN detection/alignment. Defaults calibrated in Phase 5 (docs/ML_EVALUATION.md).
    mtcnn_margin: int = Field(default=20, ge=0)
    mtcnn_min_face_size: int = Field(default=40, ge=10)
    mtcnn_min_probability: float = Field(default=0.95, ge=0.0, le=1.0)

    # Matching thresholds (cosine similarity), calibrated from the aligned LFW evaluation
    # (docs/ML_EVALUATION.md). These are STOCK VGGFace2's measured FAR = 0.1% and FAR = 1%
    # operating points; the fine-tuned checkpoint would need 0.55 / 0.43 instead. The numbers
    # are not transferable between models.
    # Re-measured on 12.4 million impostor pairs (docs/ML_PIPELINE.md, 2026-10-14): 0.47 is
    # FAR 0.48% and 0.39 is FAR 1.5% per comparison; the FAR = 0.1% point is 0.563. Kept, because
    # every stricter setting measured costs genuine students; the trade-offs are recorded there.
    match_accept: float = Field(default=0.47, ge=0.0, le=1.0)
    match_review: float = Field(default=0.39, ge=0.0, le=1.0)
    match_margin: float = Field(default=0.05, ge=0.0, le=1.0)
    # How a student's several enrollment photos become one score: "max" (their best photo),
    # "mean" (the average similarity) or "centroid". The thresholds above are calibrated for one
    # rule and do not carry over to another (docs/ML_PIPELINE.md, R-COMBINE).
    match_combine: Literal["max", "mean", "centroid"] = "max"
    # Two-photo agreement (docs/ML_PIPELINE.md, R-AGREE): the mean of the best student's two best
    # photos must clear MATCH_ACCEPT / MATCH_REVIEW too, so a face resembling only one photo of a
    # student is not that student. No new threshold, no re-enrollment (vectors are unchanged).
    match_two_photo_agreement: bool = True
    # The auto-mark level (docs/ML_PIPELINE.md Part 3, R-LEVEL): an accept scoring below it becomes
    # a suggestion ("Needs your decision") instead of a mark, in live attendance and exam
    # arrivals. MATCH_ACCEPT was calibrated per comparison; a class camera compares every face
    # with every photo of every roster student. Empty or unset turns it off.
    # 0.70 by default since 2026-11-05 (the team's decision).
    match_auto_mark_level: float | None = Field(default=0.70, ge=0.0, le=1.0)
    # One face, one identity (ARCHITECTURE.md §5.9). A new enrollment photo this similar to
    # another student's is the same photograph: refused, no override. Tiers 2 and 3 reuse
    # MATCH_ACCEPT and MATCH_REVIEW. Calibrated in docs/ML_PIPELINE.md §7.
    duplicate_same_image_similarity: float = Field(default=0.97, ge=0.0, le=1.0)
    # Tier 2 ("likely the same person", blocked) and tier 3 ("possible match", asked). Unset, they
    # are MATCH_ACCEPT and MATCH_REVIEW. Those suit one face against a roster; against a whole
    # university they flag many different people (ARCHITECTURE.md §5.9: at 0.47, 98% of
    # enrollments in a 530-student LFW university). A team decision: see .env.example.
    duplicate_likely_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    duplicate_possible_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    # Students a director confirmed are different people (twins): when they are a frame's best
    # two candidates and lead by less than this, the face goes to the instructor instead of being
    # marked. 0 turns the rule off.
    twin_review_margin: float = Field(default=0.10, ge=0.0, le=1.0)
    confirm_k: int = Field(default=3, ge=1)
    # The instructor's "Dismiss" on a suggestion holds for the rest of that session: the camera
    # stops suggesting that student (it may still mark them at or above the auto-mark level).
    # Off, a dismissed suggestion comes back on the next frame that suggests it, as before.
    suggestion_dismiss_for_session: bool = True
    confirm_window_seconds: float = Field(default=10.0, gt=0)

    @field_validator(
        "duplicate_likely_similarity",
        "duplicate_possible_similarity",
        "match_auto_mark_level",
        mode="before",
    )
    @classmethod
    def _empty_means_unset(cls, value: object) -> object:
        """`DUPLICATE_LIKELY_SIMILARITY=` (as .env.example leaves it) means "use MATCH_ACCEPT"."""
        return None if isinstance(value, str) and not value.strip() else value


class EnrollmentSettings(BaseSettings):
    """Enrollment (spec §4.3): photos are held in memory only, never written anywhere."""

    # Enrollment (spec §4.3): photos are held in memory only, never written anywhere.
    enroll_min_photos: int = Field(default=3, ge=1)
    enroll_max_photos: int = Field(default=5, ge=1)
    # Measured with stock VGGFace2 on real photographs taken years apart: 0.798 and 0.801.
    # A different person scores about 0.03-0.05, so 0.60 sits well clear of both.
    enroll_consistency: float = Field(default=0.60, ge=0.0, le=1.0)
    enroll_max_photo_bytes: int = Field(default=8 * 1024 * 1024, gt=0)
    # The photo quality gate (mrsad_ml QualityConfig; docs/ML_PIPELINE.md, R-QUALITY): refuse a
    # blurred, dark, overexposed, washed-out, small, tilted or turned-away photo, with a reason
    # the director can act on. Off by default: its thresholds were calibrated on LFW press
    # photographs, so check it against your own enrollment captures before turning it on.
    enroll_quality_gate: bool = False
