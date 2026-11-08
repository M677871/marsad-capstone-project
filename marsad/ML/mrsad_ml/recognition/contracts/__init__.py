"""The roles a model plays in recognition, as small `Protocol`s: `FaceDetector`, `Embedder` and
`Matcher`. Callers depend on these, never on a concrete model, so a model can be swapped without
editing them; anything with the right methods fits, and mypy checks that it does.
"""
