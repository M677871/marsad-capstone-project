import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import DataTable from './DataTable.jsx';
import { downloadExport, useSessionStudents } from '../services/reporting.service.js';
import {
  SESSION_STATUS_TEXT,
  SESSION_STATUS_TONE,
  cellView,
  markedBy,
  onlyTime,
  shortDate,
} from '../utils/present.js';
import { exportQuery, initialTable } from '../utils/table.js';

export default function SessionReport({ sessionId }) {
  const { token } = useAuth();
  const [state, setState] = useState(() => initialTable());
  const result = useSessionStudents(sessionId, state);
  const header = result.data?.session;

  const columns = [
    { key: 'name', label: 'Student', required: true, sortable: true, wrap: 'dt-name', render: (row) => row.name },
    { key: 'student_number', label: 'Number', sortable: true, render: (row) => row.student_number },
    { key: 'section', label: 'Section', sortable: true, wrap: 'dt-text dt-section', render: (row) => row.section_name },
    {
      key: 'status',
      label: 'Status',
      sortable: true,
      render: (row) => {
        const view = cellView(row.cell, { inSession: true, finalized: header?.session.finalized ?? true });
        return (
          <span className="dt-indicator">
            <span className={`mcell ${view.kind}`} aria-hidden="true">
              {view.symbol}
            </span>
            {view.text}
          </span>
        );
      },
    },
    { key: 'timestamp', label: 'Recorded', sortable: true, render: (row) => (row.cell ? onlyTime(row.cell.timestamp) : '—') },
    {
      key: 'confidence',
      label: 'Confidence',
      numeric: true,
      sortable: true,
      render: (row) => (row.cell?.confidence != null ? `${Math.round(row.cell.confidence * 100)}%` : '—'),
    },
    { key: 'marked_by', label: 'Marked by', wrap: 'dt-text', render: (row) => markedBy(row.cell) },
    { key: 'review_status', label: 'Review', render: (row) => row.cell?.review_status ?? '—' },
  ];

  return (
    <div className="card session-register" role="region" aria-label="Session register">
      <div className="row">
        <SectionLabel>Session register</SectionLabel>
        {header && (
          <StatusPill tone={SESSION_STATUS_TONE[header.session.status]}>
            {SESSION_STATUS_TEXT[header.session.status]}
          </StatusPill>
        )}
        {header && (
          <span className="meta">
            {shortDate(header.session.session_date)} {onlyTime(header.session.start_time)} ·{' '}
            {header.session.section_names.join(', ')} · {header.present} present
            {header.session.finalized ? ` · ${header.absent} absent` : ' · not finalized'}
          </span>
        )}
      </div>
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
