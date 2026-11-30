import { useEffect, useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { EmptyState, StatusPill } from '../../../shared/ui/Pieces.jsx';
import DataTable from './DataTable.jsx';
import { downloadExport, useMatrix } from '../services/reporting.service.js';
import { apiFilters } from '../utils/filters.js';
import { THRESHOLD, cellDetails, cellView, onlyTime, percent, shortDate } from '../utils/present.js';
import { exportQuery } from '../utils/table.js';
import StatusFilter, { useStatusFilter } from './StatusFilter.jsx';

export default function MatrixTab({ filters, table, onOpenStudent }) {
  const { token } = useAuth();
  const [state, setState] = table;
  const [status, setStatus] = useStatusFilter();
  const matrix = useMatrix(filters, state, status ? { status } : {});
  const sessions = matrix.data?.sessions ?? [];
  const [tip, setTip] = useState(null);
  const tipAnchor = tip?.anchor;
  useEffect(() => {
    if (!tipAnchor) return undefined;
    const reposition = () => {
      const box = tipAnchor.getBoundingClientRect();
      const region = tipAnchor.closest('.dt-scroll')?.getBoundingClientRect();
      const outsideRegion = region && (
        box.right < region.left || box.left > region.right || box.bottom < region.top || box.top > region.bottom
      );
      const outsideViewport = box.bottom < 0 || box.top > window.innerHeight;
      const position = tipPosition(box);
      setTip((current) => {
        if (current?.anchor !== tipAnchor) return current;
        if (!tipAnchor.isConnected || outsideRegion || outsideViewport) return null;
        return { ...current, ...position };
      });
    };
    const frame = window.requestAnimationFrame(reposition);
    window.addEventListener('scroll', reposition, true);
    window.addEventListener('resize', reposition);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener('scroll', reposition, true);
      window.removeEventListener('resize', reposition);
    };
  }, [tipAnchor]);

  const columns = [
    {
      key: 'name',
      label: 'Student',
      required: true,
      sortable: true,
      wrap: 'dt-name',
      render: (row) => (
        <>
          <button type="button" className="text-button link" onClick={() => onOpenStudent(row.student.student_id)}>
            {row.student.name}
          </button>
          <span className="meta dt-student-number" title={row.student.student_number}>
            {row.student.student_number}
          </span>
          {row.student.enrollment_status === 'dropped' && <StatusPill tone="danger">dropped</StatusPill>}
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
      numeric: true,
      render: (row) => row.student.occasions - row.student.absences,
    },
    { key: 'absences', label: 'Absent', numeric: true, sortable: true, render: (row) => row.student.absences },
    {
      key: 'attendance_rate',
      label: 'Attendance %',
      numeric: true,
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
        <div
          role="tooltip"
          id="matrix-tip"
          className={`mtip${tip.above ? ' above' : ''}`}
          style={{ '--tip-x': `${tip.x}px`, top: tip.y }}
        >
          <strong>{tip.text}</strong>
          {tip.lines.map((line) => (
            <span key={line}>{line}</span>
          ))}
        </div>
      )}
      {matrix.data && sessions.length === 0 && (
        <EmptyState compact icon="calendar">No attendance sessions in this range yet.</EmptyState>
      )}
      <p className="meta">
        Present, Absent and Attendance % are the official totals for the semester, from finalized
        sessions and settled exams — exam absences included — so they can exceed the absences
        visible in the columns here.
      </p>
    </div>
  );
}

function tipPosition(box) {
  const above = window.innerHeight - box.bottom < 140;
  return { x: box.left + box.width / 2, y: above ? box.top - 6 : box.bottom + 6, above };
}

function MatrixCell({ row, index, session, active, onTip }) {
  const cell = row.cells[index];
  const view = cellView(cell, { inSession: row.in_session[index], finalized: session.finalized });
  const lines = cellDetails(cell, session);
  const key = `${row.student.student_id}:${index}`;
  const show = ({ currentTarget: anchor }) => {
    onTip({ key, text: view.text, lines, anchor, ...tipPosition(anchor.getBoundingClientRect()) });
  };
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
      onClick={show}
      onKeyDown={(event) => {
        if (event.key === 'Escape') hide();
      }}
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
