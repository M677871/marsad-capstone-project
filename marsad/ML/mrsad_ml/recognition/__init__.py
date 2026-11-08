"""Recognition: who is this face. Enrollment, live attendance and exam arrivals all run on it.

Layers (docs/ML_ARCHITECTURE.md):

| Layer | Holds |
|---|---|
| `config/` | every threshold, size and model fact, and the alignment templates |
| `domain/` | the values it computes: detections, vectors, scores, decisions, sightings, quality |
| `contracts/` | the roles a model plays: `FaceDetector`, `Embedder`, `Matcher` |
| `preprocessing/` | pure arithmetic on a face: the similarity transform, quality measurements |
| `rules/` | the decisions: accept/review/reject, twins, consistency, scoring, duplicates, quality |
| `tracking/` | K-of-T confirmation over time |
| `versioning/` | the `model_version` of a pipeline variant |
| `pipelines/` | detector + embedder, composed |
| `infrastructure/` | loading, inference, imaging: the only code importing torch, facenet, PIL |
"""
