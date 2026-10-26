import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { StatusPill } from '../../../shared/components/Pieces.jsx';
import DataTable from './DataTable.jsx';
import { downloadExport, useMatrix } from '../services/reporting.service.js';
import { apiFilters } from '../utils/filters.js';
import { THRESHOLD, cellDetails, cellView, onlyTime, percent, shortDate } from '../utils/present.js';
import { exportQuery } from '../utils/table.js';
import StatusFilter, { useStatusFilter } from './StatusFilter.jsx';

/**
 * Students down, sessions across, like a register. Each cell carries a symbol as well as a colour
 * and explains itself on hover or keyboard focus. Draft sessions are columns too, visibly marked,
 * and count for nothing until an instructor finalizes them.
 */
export default function MatrixTab({ filters, table, onOpenStudent }) {
  const { token } = useAuth();
  const [state, setState] = table;
  const [status, setStatus] = useStatusFilter();
  const matrix = useMatrix(filters, state, status ? { status } : {});
  const sessions = matrix.data?.sessions ?? [];
  // One tooltip for the whole matrix, placed beside the cell being hovered or focused. Fixed
  // positioning keeps it clear of the scrolling table's edges.
  const [tip, setTip] = useState(null);

  const columns = [
    {
      key: 'name',
      label: 'Student',
      required: true,
      sortable: true,
      className: 'sticky-col',
      render: (row) => (
        <>
          <button type="button" className="text-button link" onClick={() => onOpenStudent(row.student.student_id)}>
            {row.student.name}
            <span className="meta"> {row.student.student_number}</span>
          </button>
          {row.student.enrollment_status === 'dropped' && <StatusPill>dropped</StatusPill>}
        </>
      ),
    },
    ...sessions.map((session, index) => ({
      key: `session:${session.session_id}`,
      label: `${shortDate(session.session_date)} ${onlyTime(session.start_time)}`,
      toggleable: false,
      className: `mcol${session.finalized ? '' : ' draft'}`,
      header: (
        <span className="mhead">
          <span>{shortDate(session.session_date)}</span>
          <span className="meta">{onlyTime(session.start_time)}</span>
          {!session.finalized && <span className="badge-draft">Draft</span>}
        </span>
      ),
      render: (row) => (
        <MatrixCell row={row} index={index} session={session} active={tip?.key === `${row.student.student_id}:${index}`} onTip={setTip} />
      ),
    })),
    {
      key: 'present',
      label: 'Present',
      render: (row) => row.student.occasions - row.student.absences,
    },
    { key: 'absences', label: 'Absent', sortable: true, render: (row) => row.student.absences },
    {
      key: 'attendance_rate',
      label: 'Attendance %',
      sortable: true,
      render: (row) => (
        <>
          {percent(row.student.attendance_rate)}{' '}
          <span className="meta">of {row.student.occasions}</span>
        </>
      ),
    },
    {
      key: 'threshold_status',
      label: 'Status',
      sortable: true,
      render: (row) => (
        <StatusPill tone={THRESHOLD[row.student.threshold_status].tone}>
          {THRESHOLD[row.student.threshold_status].label}
        </StatusPill>
      ),
    },
  ];

  return (
    <div className="card">
      <p className="section-label">Attendance matrix</p>
      <Legend />
      <DataTable
        label="Attendance matrix"
        columns={columns}
        rowKey={(row) => row.student.student_id}
        result={matrix}
        state={state}
        onState={setState}
        stickyFirst
        searchLabel="Search students"
        toolbar={<StatusFilter value={status} onChange={setStatus} />}
        emptyText="No students match."
        onExport={(format) =>
          downloadExport(token, '/api/reports/export/matrix', {
            ...apiFilters(filters),
            ...exportQuery(state, columns),
            ...(status ? { status } : {}),
            format,
          })
        }
      />
      {tip && (
        <div role="tooltip" id="matrix-tip" className="mtip" style={{ left: tip.x, top: tip.y }}>
          <strong>{tip.text}</strong>
          {tip.lines.map((line) => (
            <span key={line}>{line}</span>
          ))}
        </div>
      )}
      {matrix.data && sessions.length === 0 && (
        <p className="meta">No attendance sessions in this range yet.</p>
      )}
      <p className="meta">
        Present, Absent and Attendance % are the official totals for the semester, from finalized
        sessions and settled exams — exam absences included — so they can exceed the absences
        visible in the columns here.
      </p>
    </div>
  );
}

function MatrixCell({ row, index, session, active, onTip }) {
  const cell = row.cells[index];
  const view = cellView(cell, { inSession: row.in_session[index], finalized: session.finalized });
  const lines = cellDetails(cell, session);
  const key = `${row.student.student_id}:${index}`;
  const show = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    onTip({ key, text: view.text, lines, x: box.left + box.width / 2, y: box.bottom + 6 });
  };
  // Leaving a cell hides only that cell's tooltip: by then another cell may own it (focus can
  // scroll the grid under a still mouse, and the old cell's mouseleave arrives afterwards).
  const hide = () => onTip((current) => (current?.key === key ? null : current));
  return (
    <button
      type="button"
      className={`mcell ${view.kind}${session.finalized ? '' : ' draft'}`}
      aria-label={`${row.student.name}, ${lines[0]}: ${view.text}`}
      aria-describedby={active ? 'matrix-tip' : undefined}
      onMouseEnter={show}
      onFocus={show}
      onMouseLeave={hide}
      onBlur={hide}
    >
      <span aria-hidden="true">{view.symbol}</span>
    </button>
  );
}

function Legend() {
  return (
    <ul className="legend" aria-label="Legend">
      <li>
        <span className="mcell present" aria-hidden="true">✓</span> Present
      </li>
      <li>
        <span className="mcell absent" aria-hidden="true">✗</span> Absent
      </li>
      <li>
        <span className="mcell overridden-present" aria-hidden="true">✎✓</span> Overridden by an
        instructor
      </li>
      <li>
        <span className="mcell pending draft" aria-hidden="true">·</span> Draft session, not counted
      </li>
      <li>
        <span className="mcell none" aria-hidden="true">–</span> No record
      </li>
    </ul>
  );
}
