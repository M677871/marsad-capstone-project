import { Fragment, useEffect, useId, useState } from 'react';

import { EmptyState, ErrorMessage, Loading, ScrollRegion } from '../../../shared/ui/Pieces.jsx';
import {
  PAGE_SIZES,
  ariaSort,
  nextSort,
  pageCount,
  rangeLabel,
  toggleColumn,
  visibleColumns,
  withPage,
  withPageSize,
  withSearch,
} from '../utils/table.js';

export default function DataTable({
  label,
  columns,
  rowKey,
  result,
  state,
  onState,
  toolbar = null,
  onExport = null,
  emptyText = 'Nothing to show.',
  searchLabel = 'Search',
  expandable = null,
  stickyFirst = false,
}) {
  const shown = visibleColumns(columns, state.hidden);
  const data = result.data;
  const rows = data?.rows ?? [];
  const total = data?.total ?? 0;
  const [open, setOpen] = useState(() => new Set());

  const toggleRow = (key) =>
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <div className="dt">
      <div className="dt-toolbar">
        <SearchBox label={searchLabel} value={state.search} onSearch={(q) => onState(withSearch(state, q))} />
        {toolbar}
        <ColumnMenu columns={columns} state={state} onState={onState} />
        {onExport && <ExportButtons onExport={onExport} />}
      </div>
      <ErrorMessage error={result.error} />
      {data && (
        <ScrollRegion label={label} className="dt-scroll" aria-busy={result.isFetching}>
          <table aria-label={label} className={`dt-table${stickyFirst ? ' dt-sticky-first' : ''}`}>
            <thead>
              <tr>
                {expandable && (
                  <th scope="col" className="dt-expand">
                    <span className="visually-hidden">Details</span>
                  </th>
                )}
                {shown.map((column, index) => (
                  <th
                    key={column.key}
                    scope="col"
                    className={cellClass(column, index)}
                    aria-sort={column.sortable ? ariaSort(state, column.key) : undefined}
                  >
                    {column.sortable ? (
                      <button
                        type="button"
                        className="dt-sort"
                        onClick={() => onState(nextSort(state, column.key))}
                      >
                        {column.header ?? column.label}
                        <span aria-hidden="true" className="dt-sort-mark">
                          {state.sort === column.key ? (state.dir === 'asc' ? '▲' : '▼') : '↕'}
                        </span>
                      </button>
                    ) : (
                      (column.header ?? column.label)
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const key = rowKey(row);
                const expanded = open.has(key);
                return (
                  <Fragment key={key}>
                    <tr>
                      {expandable && (
                        <td className="dt-expand">
                          <button
                            type="button"
                            className="text-button"
                            aria-expanded={expanded}
                            aria-label={expanded ? 'Hide details' : 'Show details'}
                            onClick={() => toggleRow(key)}
                          >
                            {expanded ? '−' : '+'}
                          </button>
                        </td>
                      )}
                      {shown.map((column, index) => {
                        const Cell = index === 0 ? 'th' : 'td';
                        const content = column.render(row);
                        return (
                          <Cell key={column.key} scope={index === 0 ? 'row' : undefined} className={cellClass(column, index)}>
                            {column.wrap ? <div className={column.wrap}>{content}</div> : content}
                          </Cell>
                        );
                      })}
                    </tr>
                    {expandable && expanded && (
                      <tr className="dt-details">
                        <td colSpan={shown.length + 1}>
                          <div className="dt-details-body">{expandable(row)}</div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
          {rows.length === 0 && (
            <EmptyState compact className="dt-state" role="status">
              {emptyText}
            </EmptyState>
          )}
        </ScrollRegion>
      )}
      {!data && result.isPending && <Loading shape="table" />}
      {data && total > 0 && (
        <Pager state={state} onState={onState} total={total} page={data.page ?? state.page} />
      )}
    </div>
  );
}

function cellClass(column, index) {
  return [column.className, column.numeric && 'dt-number', index === 0 && 'dt-leading'].filter(Boolean).join(' ');
}

function SearchBox({ label, value, onSearch }) {
  const [text, setText] = useState(value);
  useEffect(() => {
    if (text === value) return undefined;
    const timer = setTimeout(() => onSearch(text), 300);
    return () => clearTimeout(timer);
  }, [text, value, onSearch]);
  return (
    <input
      type="search"
      className="dt-search"
      aria-label={label}
      placeholder={`${label}…`}
      value={text}
      onChange={(event) => setText(event.target.value)}
    />
  );
}

function ColumnMenu({ columns, state, onState }) {
  const choosable = columns.filter((column) => !column.required && column.toggleable !== false);
  if (choosable.length === 0) return null;
  return (
    <details
      className="dt-menu"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
      }}
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || !event.currentTarget.open) return;
        event.stopPropagation();
        event.currentTarget.open = false;
        event.currentTarget.querySelector('summary')?.focus();
      }}
    >
      <summary>Columns</summary>
      <div className="dt-menu-body" role="group" aria-label="Visible columns">
        {choosable.map((column) => (
          <label key={column.key} className="checkbox">
            <input
              type="checkbox"
              checked={!state.hidden.includes(column.key)}
              onChange={() => onState(toggleColumn(state, column.key))}
            />
            {column.label}
          </label>
        ))}
      </div>
    </details>
  );
}

function ExportButtons({ onExport }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const run = async (format) => {
    setBusy(format);
    setError(null);
    try {
      await onExport(format);
    } catch (problem) {
      setError(problem);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="dt-export">
      <button type="button" disabled={busy !== null} onClick={() => run('csv')}>
        {busy === 'csv' ? 'Exporting…' : 'Export CSV'}
      </button>
      <button type="button" disabled={busy !== null} onClick={() => run('xlsx')}>
        {busy === 'xlsx' ? 'Exporting…' : 'Export Excel'}
      </button>
      <ErrorMessage error={error} />
    </div>
  );
}

function Pager({ state, onState, total, page }) {
  const pages = pageCount(total, state.pageSize);
  const id = useId();
  return (
    <div className="dt-pager">
      <span className="meta" aria-live="polite">
        {rangeLabel(total, page, state.pageSize)}
      </span>
      <div className="dt-page-size">
        <label htmlFor={id} className="meta">Rows per page</label>
        <select
          id={id}
          value={state.pageSize}
          onChange={(event) => onState(withPageSize(state, Number(event.target.value)))}
        >
          {PAGE_SIZES.map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>
      </div>
      <div className="dt-page-nav">
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onState(withPage(state, page - 1, total))}
        >
          Previous
        </button>
        <span className="meta">Page {page} of {pages}</span>
        <button
          type="button"
          disabled={page >= pages}
          onClick={() => onState(withPage(state, page + 1, total))}
        >
          Next
        </button>
      </div>
    </div>
  );
}
