"""The per-course thresholds' rule. Pure: no database."""


def require_drop_not_below_warning(warning_threshold: int, drop_threshold: int) -> None:
    if drop_threshold < warning_threshold:
        raise ValueError("drop_threshold must not be below warning_threshold")
