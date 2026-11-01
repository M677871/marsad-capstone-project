"""The query parameters the workspace routes share: the filters, the table, two choices."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, Query

from app.features.reporting.workspace.services.report_filters import ReportFilters
from app.features.reporting.workspace.services.table_paging import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    TableQuery,
)


def report_filters(
    semester_id: Annotated[uuid.UUID, Query()],
    course_id: Annotated[uuid.UUID, Query()],
    section_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> ReportFilters:
    return ReportFilters(semester_id, course_id, section_id, date_from, date_to)


def table_query(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    sort: Annotated[str | None, Query(max_length=64)] = None,
    direction: Annotated[Literal["asc", "desc"], Query(alias="dir")] = "asc",
    q: Annotated[str, Query(max_length=100)] = "",
) -> TableQuery:
    return TableQuery(page, page_size, sort, direction == "desc", q)


Filters = Annotated[ReportFilters, Depends(report_filters)]
Table = Annotated[TableQuery, Depends(table_query)]
StudentStatus = Literal["ok", "warning", "drop", "at_risk"]
Enrollment = Literal["enrolled", "dropped"]
