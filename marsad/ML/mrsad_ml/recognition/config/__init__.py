"""Every number recognition is tuned to, and the model facts it depends on.

No other module of the feature holds a threshold, a size or a model name of its own: they take
their defaults from here, so one folder says what recognition is tuned to. The backend reads its
own environment (`app/core/config/`) and builds these objects from it; a value set there wins. The
defaults are the calibrated ones (docs/ML_EVALUATION.md, Phase 5; docs/ML_PIPELINE.md), and a
backend test pins the backend's defaults to these.
"""
