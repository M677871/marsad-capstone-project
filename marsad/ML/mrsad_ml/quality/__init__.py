"""Is a detected face good enough to enroll? Measurements and a verdict with reasons.

Enrollment stores a student's vectors for a whole semester, and the platform matches a face
against a student's *best* photo, so one poor enrollment photo is not harmless: a blurred or dark
face drifts towards an "average face" that sits closer to everybody. The gate refuses such
photos with a reason the director can act on (retake it closer, in better light, facing the
camera). It is configuration (`QualityConfig`), and what its thresholds measured is in
docs/ML_PIPELINE.md, experiment R-QUALITY.
"""
