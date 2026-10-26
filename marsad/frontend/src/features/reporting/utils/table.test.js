import { describe, expect, it } from 'vitest';

import {
  ariaSort,
  exportQuery,
  initialTable,
  nextSort,
  pageCount,
  rangeLabel,
  tableQuery,
  toggleColumn,
  visibleColumns,
  withPage,
  withSearch,
} from './table.js';

const COLUMNS = [
  { key: 'name', label: 'Student', required: true },
  { key: 'absences', label: 'Absences' },
  { key: 'last_seen', label: 'Last seen' },
];

describe('server-side table state', () => {
  it('cycles a column through ascending, descending and back to the default order', () => {
    let state = initialTable();
    state = nextSort(state, 'absences');
    expect([state.sort, state.dir, ariaSort(state, 'absences')]).toEqual(['absences', 'asc', 'ascending']);
    state = nextSort(state, 'absences');
    expect([state.sort, state.dir, ariaSort(state, 'absences')]).toEqual(['absences', 'desc', 'descending']);
    state = nextSort(state, 'absences');
    expect(state.sort).toBeNull();
    expect(ariaSort(state, 'absences')).toBe('none');
  });

  it('goes back to the first page whenever the order or the search changes', () => {
    const deep = { ...initialTable(), page: 4 };
    expect(nextSort(deep, 'name').page).toBe(1);
    expect(withSearch(deep, 'sara').page).toBe(1);
  });

  it('never pages past either end', () => {
    const state = initialTable();
    expect(withPage(state, 0, 60).page).toBe(1);
    expect(withPage(state, 9, 60).page).toBe(3);
    expect(pageCount(0, 25)).toBe(1);
  });

  it('asks the server for exactly one page, in order, matching the search', () => {
    const state = { ...nextSort(initialTable(), 'absences'), search: '  sara ' };
    expect(tableQuery(state)).toEqual({ page: 1, page_size: 25, q: 'sara', sort: 'absences', dir: 'asc' });
    expect(tableQuery(initialTable())).toEqual({ page: 1, page_size: 25, q: '' });
  });

  it('hides and shows columns, but never the required one', () => {
    let state = toggleColumn(initialTable(), 'absences');
    state = toggleColumn(state, 'name');
    expect(visibleColumns(COLUMNS, state.hidden).map((c) => c.key)).toEqual(['name', 'last_seen']);
    state = toggleColumn(state, 'absences');
    expect(visibleColumns(COLUMNS, state.hidden).map((c) => c.key)).toEqual(['name', 'absences', 'last_seen']);
  });

  it('exports the same view: the order, the search and only the visible columns, unpaged', () => {
    const state = { ...toggleColumn(nextSort(initialTable(), 'name'), 'last_seen'), search: 'S00' };
    expect(exportQuery(state, COLUMNS)).toEqual({
      q: 'S00',
      columns: ['name', 'absences'],
      sort: 'name',
      dir: 'asc',
    });
  });

  it('describes the rows on screen', () => {
    expect(rangeLabel(0, 1, 25)).toBe('No rows');
    expect(rangeLabel(40, 1, 25)).toBe('1–25 of 40');
    expect(rangeLabel(40, 2, 25)).toBe('26–40 of 40');
  });
});
