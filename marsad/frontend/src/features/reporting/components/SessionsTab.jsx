import { useEffect, useRef, useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import DataTable from './DataTable.jsx';
import { downloadExport, useSessionStudents, useSessions } from '../services/reporting.service.js';
import { apiFilters } from '../utils/filters.js';
import { cellView, markedBy, onlyTime, shortDate, when } from '../utils/present.js';
import { exportQuery, initialTable } from '../utils/table.js';

const STATUS_TONE = { finalized: 'success', ended: 'warning', active: 'neutral' };
const STATUS_TEXT = { finalized: 'finalized', ended: 'ended, not finalized', active: 'in progress' };

/** One row per attendance session; open one for its full per-student table. */
export default function SessionsTab({ filters, table, openSession, onOpenSession }) {
  const { token } = useAuth();
  const [state, setState] = table;
  const [status, setStatus] = useState('');
  const sessions = useSessions(filters, state, status ? { status } : {});

  const columns = [
    {
      key: 'start_time',
      label: 'Date',
      required: true,
      sortable: true,
      render: (row) => `${shortDate(row.session.session_date)} ${onlyTime(row.session.start_time)}–${onlyTime(row.session.end_time)}`,
    },
    { key: 'sections', label: 'Sections', render: (row) => row.session.section_names.join(', ') },
    { key: 'source', label: 'Source', sortable: true, render: (row) => (row.session.source === 'adhoc' ? 'extra session' : 'timetable') },
    {
      key: 'status',
      label: 'Status',
      sortable: true,
      render: (row) => (
        <StatusPill tone={STATUS_TONE[row.session.status]}>{STATUS_TEXT[row.session.status]}</StatusPill>
      ),
    },
    { key: 'present', label: 'Present', sortable: true, render: (row) => row.present },
    {
      key: 'absent',
      label: 'Absent',
      sortable: true,
      render: (row) => (row.session.finalized ? row.absent : <span className="meta">not final</span>),
    },
    {
      key: 'finalized_at',
      label: 'Finalized',
      sortable: true,
      render: (row) =>
        row.finalized_at ? (
          <>
            {when(row.finalized_at)}
            {row.finalized_by_name && <span className="meta"> by {row.finalized_by_name}</span>}
          </>
        ) : (
          '—'
        ),
    },
    {
      key: 'open',
      label: 'Register',
      required: true,
      // It shows who was present and absent; it never reopens or changes the session.
      render: (row) => {
        const open = openSession === row.session.session_id;
        return (
          <button
            type="button"
            className={open ? 'is-open' : undefined}
            aria-pressed={open}
            onClick={() => onOpenSession(open ? '' : row.session.session_id)}
          >
            {open ? 'Viewing' : 'View register'}
          </button>
        );
      },
    },
  ];

  return (
    <>
      <div className="card">
        <p className="section-label">Sessions</p>
        <DataTable
          label="Sessions"
          columns={columns}
          rowKey={(row) => row.session.session_id}
          result={sessions}
          state={state}
          onState={setState}
          searchLabel="Search sessions"
          emptyText="No attendance sessions in this range."
          toolbar={
            <select aria-label="Session status" value={status} onChange={(event) => setStatus(event.target.value)}>
              <option value="">Any status</option>
              <option value="finalized">Finalized</option>
              <option value="ended">Ended, not finalized</option>
              <option value="active">In progress</option>
            </select>
          }
          onExport={(format) =>
            downloadExport(token, '/api/reports/export/sessions', {
              ...apiFilters(filters),
              ...exportQuery(state, columns.filter((c) => c.key !== 'open')),
              ...(status ? { status } : {}),
              format,
            })
          }
        />
        <p className="meta">
          Absences exist only once a session is finalized; until then the session is a draft and
          counts for nothing.
        </p>
      </div>
      {openSession && <SessionReport sessionId={openSession} onClose={() => onOpenSession('')} />}
    </>
  );
}

function SessionReport({ sessionId, onClose }) {
  const { token } = useAuth();
  const [state, setState] = useState(() => initialTable());
  const result = useSessionStudents(sessionId, state);
  const header = result.data?.session;
  const panel = useRef(null);

  // The register opens below the sessions table, usually off-screen: bring it into view and move
  // keyboard focus to it, so choosing a session visibly does something.
  useEffect(() => {
    const node = panel.current;
    if (!node) return;
    node.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
    node.focus({ preventScroll: true });
  }, [sessionId]);

  const columns = [
    { key: 'name', label: 'Student', required: true, sortable: true, render: (row) => row.name },
    { key: 'student_number', label: 'Number', sortable: true, render: (row) => row.student_number },
    { key: 'section', label: 'Section', sortable: true, render: (row) => row.section_name },
    {
      key: 'status',
      label: 'Status',
      sortable: true,
      render: (row) => {
        const view = cellView(row.cell, { inSession: true, finalized: header?.session.finalized ?? true });
        return (
          <>
            <span className={`mcell ${view.kind}`} aria-hidden="true">
              {view.symbol}
            </span>{' '}
            {view.text}
          </>
        );
      },
    },
    { key: 'timestamp', label: 'Recorded', sortable: true, render: (row) => (row.cell ? onlyTime(row.cell.timestamp) : '—') },
    {
      key: 'confidence',
      label: 'Confidence',
      sortable: true,
      render: (row) => (row.cell?.confidence != null ? `${Math.round(row.cell.confidence * 100)}%` : '—'),
    },
    { key: 'marked_by', label: 'Marked by', render: (row) => markedBy(row.cell) },
    { key: 'review_status', label: 'Review', render: (row) => row.cell?.review_status ?? '—' },
  ];

  return (
    <div
      className="card session-register"
      ref={panel}
      tabIndex={-1}
      role="region"
      aria-label="Session register"
    >
      <div className="row">
        <SectionLabel>Session register</SectionLabel>
        {header && (
          <StatusPill tone={STATUS_TONE[header.session.status]}>
            {STATUS_TEXT[header.session.status]}
          </StatusPill>
        )}
        {header && (
          <span className="meta">
            {shortDate(header.session.session_date)} {onlyTime(header.session.start_time)} ·{' '}
            {header.session.section_names.join(', ')} · {header.present} present
            {header.session.finalized ? ` · ${header.absent} absent` : ' · not finalized'}
          </span>
        )}
        <span className="spacer" />
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
      <ErrorMessage error={result.error && !result.data ? result.error : null} />
      {header && !header.session.finalized && (
        <p role="alert" className="error">
          This session has not been finalized, so these are drafts: nobody here has an absence yet.
        </p>
      )}
      <DataTable
        label="Session register"
        columns={columns}
        rowKey={(row) => row.student_id}
        result={result}
        state={state}
        onState={setState}
        stickyFirst
        searchLabel="Search students"
        emptyText="No students in this session."
        onExport={(format) =>
          downloadExport(token, `/api/reports/sessions/${sessionId}/export`, {
            ...exportQuery(state, columns),
            format,
          })
        }
      />
    </div>
  );
}
