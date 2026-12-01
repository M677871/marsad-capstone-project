import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { StatusPill } from '../../../shared/ui/Pieces.jsx';
import DataTable from './DataTable.jsx';
import StatusFilter, { useStatusFilter } from './StatusFilter.jsx';
import StudentDetail from './StudentDetail.jsx';
import { downloadExport, useStudents } from '../services/reporting.service.js';
import { apiFilters } from '../utils/filters.js';
import { PROMPT_LABEL, THRESHOLD, percent, when } from '../utils/present.js';
import { exportQuery } from '../utils/table.js';

export default function StudentsTab({ filters, table, openStudent, onOpenStudent }) {
  const { token } = useAuth();
  const [state, setState] = table;
  const [status, setStatus] = useStatusFilter();
  const [enrollment, setEnrollment] = useState('');
  const extra = { ...(status ? { status } : {}), ...(enrollment ? { enrollment } : {}) };
  const students = useStudents(filters, state, extra);

  const columns = [
    {
      key: 'name',
      label: 'Student',
      required: true,
      sortable: true,
      wrap: 'dt-name',
      render: (row) => (
        <>
          <button type="button" className="text-button link" onClick={() => onOpenStudent(row.student_id)}>
            {row.name}
          </button>
          {row.enrollment_status === 'dropped' && <StatusPill tone="danger">dropped</StatusPill>}
        </>
      ),
    },
    { key: 'student_number', label: 'Number', sortable: true, render: (row) => row.student_number },
    { key: 'section', label: 'Section', sortable: true, wrap: 'dt-text dt-section', render: (row) => row.section_name },
    {
      key: 'sessions_attended',
      label: 'Sessions attended',
      numeric: true,
      sortable: true,
      render: (row) => row.sessions_attended,
    },
    { key: 'absences', label: 'Absences', numeric: true, sortable: true, render: (row) => row.absences },
    {
      key: 'attendance_rate',
      label: 'Attendance %',
      numeric: true,
      sortable: true,
      render: (row) => (
        <>
          {percent(row.attendance_rate)} <span className="meta">of {row.occasions}</span>
        </>
      ),
    },
    {
      key: 'threshold_status',
      label: 'Status',
      sortable: true,
      render: (row) => (
        <StatusPill tone={THRESHOLD[row.threshold_status].tone}>
          {THRESHOLD[row.threshold_status].label}
        </StatusPill>
      ),
    },
    {
      key: 'warning_sent_at',
      label: 'Warning sent',
      sortable: true,
      render: (row) => row.warning_sent_at ? (
        <>Yes<div className="meta dt-secondary">{when(row.warning_sent_at)}</div></>
      ) : 'No',
    },
    {
      key: 'drop_prompt_status',
      label: 'Drop decision',
      sortable: true,
      render: (row) =>
        row.drop_prompt_status ? (
          <>
            {PROMPT_LABEL[row.drop_prompt_status] ?? row.drop_prompt_status}
            {row.drop_decided_at && <div className="meta dt-secondary">{when(row.drop_decided_at)}</div>}
            {row.drop_decided_at && row.drop_decided_by_name && (
              <div className="meta dt-text">by {row.drop_decided_by_name}</div>
            )}
          </>
        ) : (
          'None'
        ),
    },
    { key: 'exam_absences', label: 'Exam absences', numeric: true, sortable: true, render: (row) => row.exam_absences },
    {
      key: 'flags',
      label: 'Flagged for review',
      numeric: true,
      sortable: true,
      render: (row) =>
        row.flags ? (
          <>
            {row.flags}
            {row.flags_unreviewed > 0 && <span className="meta"> ({row.flags_unreviewed} unreviewed)</span>}
          </>
        ) : (
          0
        ),
    },
    { key: 'last_seen', label: 'Last seen', sortable: true, render: (row) => when(row.last_seen) },
  ];

  return (
    <>
      <div className="card">
        <p className="section-label">Students</p>
        <DataTable
          label="Students"
          columns={columns}
          rowKey={(row) => row.student_id}
          result={students}
          state={state}
          onState={setState}
          stickyFirst
          searchLabel="Search students"
          emptyText="No students match."
          toolbar={
            <>
              <StatusFilter value={status} onChange={setStatus} />
              <select aria-label="Enrollment" value={enrollment} onChange={(event) => setEnrollment(event.target.value)}>
                <option value="">Enrolled and dropped</option>
                <option value="enrolled">Enrolled</option>
                <option value="dropped">Dropped</option>
              </select>
            </>
          }
          onExport={(format) =>
            downloadExport(token, '/api/reports/export/students', {
              ...apiFilters(filters),
              ...exportQuery(state, columns),
              ...extra,
              format,
            })
          }
        />
        <p className="meta">
          Absences are the official count — the same number the absence automation acted on — for
          the whole semester, lectures and exams together.
        </p>
      </div>
      {openStudent && (
        <StudentDetail filters={filters} studentId={openStudent} onClose={() => onOpenStudent('')} />
      )}
    </>
  );
}
