"""The composition root: the one place that builds the models of both features and decides when.

`ModelLoader` lives here because it builds recognition's and proctoring's adapters, so it can
belong to neither feature (docs/ML_ARCHITECTURE.md, D-MLA-1).
"""
