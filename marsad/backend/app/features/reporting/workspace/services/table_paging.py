from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 200
EXPORT_LIMIT = 10_000


@dataclass(frozen=True)
class TableQuery:
    page: int = 1
    page_size: int | None = DEFAULT_PAGE_SIZE
    sort: str | None = None
    descending: bool = False
    search: str = ""


@dataclass
class TablePage[RowT]:
    rows: list[RowT]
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
    """Search, then sort, then cut one page."""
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
