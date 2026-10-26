"""The reproducible evaluation harness for Mrsad's two ML pipelines (docs/ML_PIPELINE.md).

Nothing here is application code, and nothing here trains anything. It drives the real
`mrsad_ml` code over fixed data and writes numbers:

* `lfw`        the fixed recognition data set (LFW identities and unknown faces), chosen
               deterministically so every run sees the same images;
* `faces`      detection and embedding through `mrsad_ml`, with an on-disk cache outside the
               repository so a pipeline variant only recomputes what it changes;
* `metrics`    verification (TAR at FAR, EER), roster identification with the platform's own
               decision rule, and K-of-T sessions with the platform's own tracker;
* `latency`    per-frame cost on CPU;
* `proctoring` event-level precision, recall and false alerts per hour on labelled clips.

The command-line entry points are `recognition_benchmark.py` and `proctoring_benchmark.py` one
level up.
"""
