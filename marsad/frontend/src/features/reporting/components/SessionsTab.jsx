import { useAuth } from '../../../shared/auth/context.js';
import { StatusPill } from '../../../shared/ui/Pieces.jsx';
import DataTable from './DataTable.jsx';
import { downloadExport, useSessions } from '../services/reporting.service.js';
import { apiFilters } from '../utils/filters.js';
import { SESSION_STATUS_TEXT, SESSION_STATUS_TONE, onlyTime, shortDate, when } from '../utils/present.js';
import { exportQuery } from '../utils/table.js';

export default function SessionsTab({ filters, table, statusFilter, onOpenSession }) {
  const { token } = useAuth();
  const [state, setState] = table;
  const [status, setStatus] = statusFilter;
  const sessions = useSessions(filters, state, status ? { status } : {});

  const columns = [
    {
      key: 'start_time',
      label: 'Date',
      required: true,
      sortable: true,
      render: (row) => `${shortDate(row.session.session_date)} ${onlyTime(row.session.start_time)}–${onlyTime(row.session.end_time)}`,
    },
    { key: 'sections', label: 'Sections', wrap: 'dt-text dt-section', render: (row) => row.session.section_names.join(', ') },
    { key: 'source', label: 'Source', sortable: true, render: (row) => (row.session.source === 'adhoc' ? 'extra session' : 'timetable') },
    {
      key: 'status',
      label: 'Status',
      sortable: true,
      render: (row) => (
        <StatusPill tone={SESSION_STATUS_TONE[row.session.status]}>{SESSION_STATUS_TEXT[row.session.status]}</StatusPill>
      ),
    },
    { key: 'present', label: 'Present', numeric: true, sortable: true, render: (row) => row.present },
    {
      key: 'absent',
      label: 'Absent',
      numeric: true,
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
            {row.finalized_by_name && <div className="meta dt-text">by {row.finalized_by_name}</div>}
          </>
        ) : (
          '—'
        ),
    },
    {
      key: 'open',
      label: 'Register',
      required: true,
      render: (row) => (
        <button type="button" onClick={() => onOpenSession(row.session.session_id)}>
          View register
        </button>
      ),
    },
  ];

  return (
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
  );
}
