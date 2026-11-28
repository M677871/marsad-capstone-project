import { useAuth } from '../../../shared/auth/context.js';
import { StatusPill } from '../../../shared/ui/Pieces.jsx';
import DataTable from './DataTable.jsx';
import ExamReport from './ExamReport.jsx';
import { downloadExport, useExams } from '../services/reporting.service.js';
import { apiFilters } from '../utils/filters.js';
import { when } from '../utils/present.js';
import { exportQuery } from '../utils/table.js';

export default function ExamsTab({ filters, table, openExam, onOpenExam }) {
  const { token } = useAuth();
  const [state, setState] = table;
  const exams = useExams(filters, state);

  const columns = [
    { key: 'start_time', label: 'Started', required: true, sortable: true, render: (row) => when(row.start_time) },
    {
      key: 'status',
      label: 'Status',
      sortable: true,
      render: (row) => (
        <StatusPill tone={row.provisional ? 'warning' : 'success'}>
          {row.provisional ? 'still running' : 'ended'}
        </StatusPill>
      ),
    },
    { key: 'sections', label: 'Sections', wrap: 'dt-text dt-section', render: (row) => row.section_names.join(', ') },
    { key: 'present', label: 'Present', numeric: true, sortable: true, render: (row) => row.present },
    { key: 'absent', label: 'Absent', numeric: true, sortable: true, render: (row) => row.absent },
    { key: 'pending', label: 'Not settled', numeric: true, render: (row) => row.pending },
    { key: 'flagged_students', label: 'Flagged', numeric: true, sortable: true, render: (row) => row.flagged_students },
    {
      key: 'events_unreviewed',
      label: 'Unreviewed flags',
      numeric: true,
      sortable: true,
      render: (row) => row.events_unreviewed,
    },
    {
      key: 'open',
      label: 'Report',
      required: true,
      render: (row) => (
        <button type="button" onClick={() => onOpenExam(row.exam_id)}>
          Open report
        </button>
      ),
    },
  ];

  return (
    <>
      <div className="card">
        <p className="section-label">Past exams</p>
        <DataTable
          label="Past exams"
          columns={columns}
          rowKey={(row) => row.exam_id}
          result={exams}
          state={state}
          onState={setState}
          searchLabel="Search exams"
          emptyText="No exams held in this range."
          onExport={(format) =>
            downloadExport(token, '/api/reports/export/exams', {
              ...apiFilters(filters),
              ...exportQuery(state, columns.filter((c) => c.key !== 'open')),
              format,
            })
          }
        />
      </div>
      {openExam && <ExamReport examId={openExam} filters={filters} onClose={() => onOpenExam('')} />}
    </>
  );
}
