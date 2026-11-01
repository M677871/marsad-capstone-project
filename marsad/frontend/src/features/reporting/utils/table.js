// Table state for the server-side tables: sorting, paging, search, visible columns. The server
// does the work; this only decides what to ask it for and how to describe the result.

export const PAGE_SIZES = [25, 50, 100];

export function initialTable({ sort = null, dir = 'asc', pageSize = 25 } = {}) {
  return { sort, dir, page: 1, pageSize, search: '', hidden: [] };
}

/** Clicking a column: sort by it ascending, then descending, then back to the default order. */
export function nextSort(state, key) {
  if (state.sort !== key) return { ...state, sort: key, dir: 'asc', page: 1 };
  if (state.dir === 'asc') return { ...state, dir: 'desc', page: 1 };
  return { ...state, sort: null, dir: 'asc', page: 1 };
}

export function ariaSort(state, key) {
  if (state.sort !== key) return 'none';
  return state.dir === 'asc' ? 'ascending' : 'descending';
}

export function withSearch(state, search) {
  return { ...state, search, page: 1 };
}

export function withPageSize(state, pageSize) {
  return { ...state, pageSize, page: 1 };
}

export function withPage(state, page, total) {
  return { ...state, page: Math.min(Math.max(1, page), pageCount(total, state.pageSize)) };
}

export function toggleColumn(state, key) {
  const hidden = state.hidden.includes(key)
    ? state.hidden.filter((k) => k !== key)
    : [...state.hidden, key];
  return { ...state, hidden };
}

/** Columns still shown. A column marked `required` (the name) can never be hidden. */
export function visibleColumns(columns, hidden) {
  return columns.filter((column) => column.required || !hidden.includes(column.key));
}

/** What the API is asked for: one page, in the chosen order, matching the search. */
export function tableQuery(state) {
  const query = { page: state.page, page_size: state.pageSize, q: state.search.trim() };
  if (state.sort) {
    query.sort = state.sort;
    query.dir = state.dir;
  }
  return query;
}

/** What an export is asked for: the same view without paging, only the visible columns. */
export function exportQuery(state, columns) {
  const query = { q: state.search.trim(), columns: visibleColumns(columns, state.hidden).map((c) => c.key) };
  if (state.sort) {
    query.sort = state.sort;
    query.dir = state.dir;
  }
  return query;
}

export function pageCount(total, pageSize) {
  return Math.max(1, Math.ceil(total / pageSize));
}

export function rangeLabel(total, page, pageSize) {
  if (!total) return 'No rows';
  const first = (page - 1) * pageSize + 1;
  const last = Math.min(total, page * pageSize);
  return `${first}–${last} of ${total}`;
}
