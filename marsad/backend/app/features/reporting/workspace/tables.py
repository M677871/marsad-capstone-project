"""Paging, sorting and searching a scoped result, on the server.

Every workspace table is computed for its scope and then cut down here, so the browser only ever
receives the page it shows. A scope is one course in one semester, so its full set is small
enough to order in memory — which is also what lets a table sort by a *derived* figure such as
the official absence count, something a database ORDER BY could not see without a second
definition of that count.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 200
#: An export is the whole filtered view, but never unbounded.
EXPORT_LIMIT = 10_000


@dataclass(frozen=True)
class TableQuery:
    page: int = 1
    #: None means every matching row (exports only).
    page_size: int | None = DEFAULT_PAGE_SIZE
    sort: str | None = None
    descending: bool = False
    search: str = ""


@dataclass
class TablePage[RowT]:
    rows: list[RowT]
    #: Matching rows after search and filters, before paging.
    total: int
    page: int
    page_size: int


def matches(text: str, search: str) -> bool:
    """Every word of the search appears somewhere in the row's text, ignoring case."""
    haystack = text.casefold()
    return all(word in haystack for word in search.casefold().split())


def apply[RowT](
    rows: Sequence[RowT],
    query: TableQuery,
    *,
    sort_keys: Mapping[str, Callable[[RowT], Any]],
    default_sort: str,
    search_text: Callable[[RowT], str],
) -> TablePage[RowT]:
    """Search, then sort, then cut one page. Blank values sort last in either direction, and
    ties keep the order the rows came in (each view supplies them in a sensible order)."""
    found = [row for row in rows if matches(search_text(row), query.search)]
    key = sort_keys.get(query.sort or default_sort, sort_keys[default_sort])
    known = [row for row in found if key(row) is not None]
    blank = [row for row in found if key(row) is None]
    known.sort(key=key, reverse=query.descending)
    ordered = known + blank

    if query.page_size is None:
        limit = min(len(ordered), EXPORT_LIMIT)
        return TablePage(rows=ordered[:limit], total=len(ordered), page=1, page_size=limit)
    size = max(1, min(query.page_size, MAX_PAGE_SIZE))
    last_page = max(1, -(-len(ordered) // size))
    page = max(1, min(query.page, last_page))
    start = (page - 1) * size
    return TablePage(
        rows=ordered[start : start + size], total=len(ordered), page=page, page_size=size
    )
