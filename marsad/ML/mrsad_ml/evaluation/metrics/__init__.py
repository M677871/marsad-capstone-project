"""Recognition metrics, computed with the platform's own decision code.

Three views of the same vectors, from the most abstract to the closest to a classroom:

* **verification** (`verification_metrics.py`): every genuine pair (same person) against every
  impostor pair (different people). TAR at FAR 0.1% and 1%, the EER, and what the platform's two
  thresholds mean on this data. Comparable in kind to ML_EVALUATION.md, but over all pairs of a
  fixed subset rather than LFW's 6 000 listed pairs, so far more impostor pairs back the
  FAR = 0.1% point.
* **identification** (`identification_metrics.py`): simulated rosters. Each roster student is
  enrolled from their first photos that show exactly one face (spec §4.3) and must pass the
  platform's batch-consistency rule (`enrollment_gallery.py`); their other photos are queries,
  and so are faces of people *not* on the roster. Every query is scored the way
  `best_per_student` does it (`roster_candidates.py`) and decided by `mrsad_ml`'s `decide` with
  the platform's thresholds and margin.
* **sessions** (`session_metrics.py`): K-of-T. A student sits in front of the camera at 5 frames a
  second; each frame is one of their query photos; the platform's `AttendanceTracker` decides when
  they are marked.

LFW is press photography of adults, so these numbers describe the pipeline on hard still photos,
not a prediction of a classroom (ML_EVALUATION.md, "What LFW does and does not tell us").

The harness imports this layer as one name (`from mrsad_ml.evaluation import metrics`), so it
re-exports what the harness calls.
"""

from mrsad_ml.evaluation.metrics.enrollment_gallery import Enrolled, Gallery, build_gallery
from mrsad_ml.evaluation.metrics.identification_metrics import Tally, identification
from mrsad_ml.evaluation.metrics.session_metrics import sessions
from mrsad_ml.evaluation.metrics.verification_metrics import verification

__all__ = [
    "Enrolled",
    "Gallery",
    "Tally",
    "build_gallery",
    "identification",
    "sessions",
    "verification",
]
