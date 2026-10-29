"""The query parameters the workspace routes share."""

from app.features.reporting.workspace.dependencies.workspace_dependencies import (
    Enrollment,
    Filters,
    StudentStatus,
    Table,
    report_filters,
    table_query,
)

__all__ = ["Enrollment", "Filters", "StudentStatus", "Table", "report_filters", "table_query"]
