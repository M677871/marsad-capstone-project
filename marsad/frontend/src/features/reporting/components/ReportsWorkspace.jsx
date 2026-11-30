import { useCallback, useEffect, useState } from 'react';
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router';

import ExamsTab from './ExamsTab.jsx';
import FilterBar from './FilterBar.jsx';
import MatrixTab from './MatrixTab.jsx';
import OverviewTab from './OverviewTab.jsx';
import SessionsTab from './SessionsTab.jsx';
import StudentsTab from './StudentsTab.jsx';
import Tabs from './Tabs.jsx';
import { useHistoryIndex } from '../services/reporting.service.js';
import {
  TABS,
  dateRangeProblem,
  detailPath,
  hasScope,
  readFilters,
  readTab,
  withChanges,
} from '../utils/filters.js';
import { initialTable } from '../utils/table.js';

export default function ReportsWorkspace() {
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);
  const tab = readTab(params);
  const index = useHistoryIndex();

  const update = useCallback(
    (patch, { replace = false } = {}) => setParams((current) => withChanges(current, patch), { replace }),
    [setParams],
  );

  // The address may name nothing yet, or a semester or course this user cannot see (an old tab,
  // the Back button after another user signed out, a colleague's link). Either way the page uses
  // the user's own, the one the filter shows, and asks the server for nothing else.
  const inScope = Boolean(
    index.data?.semesters
      .find((s) => s.semester.id === filters.semester)
      ?.courses.some((c) => c.id === filters.course),
  );
  useEffect(() => {
    const semesters = index.data?.semesters ?? [];
    if (inScope || semesters.length === 0) return;
    const semester = semesters.find((s) => s.semester.id === filters.semester) ?? semesters[0];
    const course = semester.courses.find((c) => c.id === filters.course) ?? semester.courses[0];
    if (course) {
      update({ semester: semester.semester.id, course: course.id }, { replace: true });
    }
  }, [inScope, index.data, filters.semester, filters.course, update]);

  const navigate = useNavigate();
  const location = useLocation();
  const [tables, setTables] = useState(
    () =>
      location.state?.reportTables ?? {
        matrix: initialTable(),
        students: initialTable(),
        exams: initialTable(),
        sessions: initialTable(),
        sessionStatus: '',
      },
  );
  const tableFor = (key) => [tables[key], (next) => setTables((all) => ({ ...all, [key]: next }))];

  // Back from a report page lands on this history entry: put the page where it was left.
  const savedScroll = location.state?.reportScroll;
  useEffect(() => {
    if (savedScroll === undefined) return undefined;
    const frame = requestAnimationFrame(() => {
      document.documentElement.scrollTop = savedScroll;
    });
    return () => cancelAnimationFrame(frame);
  }, [savedScroll]);

  // An exam report or a session register opens as a page of its own. This entry first keeps the
  // tables and the scroll position, so stepping back returns to them unchanged.
  const openDetail = (kind, id) => {
    navigate(
      { pathname: location.pathname, search: location.search },
      {
        replace: true,
        state: { reportTables: tables, reportScroll: document.documentElement.scrollTop },
      },
    );
    navigate(detailPath(kind, id, params), { state: { fromReports: true } });
  };

  const problem = dateRangeProblem(filters);
  const ready = hasScope(filters) && inScope && !problem;

  // Addresses from before the report pages (…&exam=… or …&session=…) still open the report.
  if (params.get('exam')) return <Navigate to={detailPath('exams', params.get('exam'), params)} replace />;
  if (params.get('session')) {
    return <Navigate to={detailPath('sessions', params.get('session'), params)} replace />;
  }

  return (
    <div className="feature-page reports-workspace">
      <div className="page-intro">
        <h1>Reports</h1>
        <p className="meta">
          Review attendance, exam records and absence decisions by semester, course or section.
          Nothing here is emailed. Warning letters and exam-absence notices are sent separately.
        </p>
      </div>

      <FilterBar index={index} filters={filters} dateProblem={problem} onChange={update} />

      <Tabs tabs={TABS} current={tab} onSelect={(key) => update({ tab: key === 'overview' ? '' : key })}>
        {ready && tab === 'overview' && <OverviewTab filters={filters} />}
        {ready && tab === 'matrix' && <MatrixTab filters={filters} table={tableFor('matrix')} onOpenStudent={(id) => update({ tab: 'students', student: id })} />}
        {ready && tab === 'students' && (
          <StudentsTab
            filters={filters}
            table={tableFor('students')}
            openStudent={params.get('student')}
            onOpenStudent={(id) => update({ student: id })}
          />
        )}
        {ready && tab === 'exams' && (
          <ExamsTab filters={filters} table={tableFor('exams')} onOpenExam={(id) => openDetail('exams', id)} />
        )}
        {ready && tab === 'sessions' && (
          <SessionsTab
            filters={filters}
            table={tableFor('sessions')}
            statusFilter={tableFor('sessionStatus')}
            onOpenSession={(id) => openDetail('sessions', id)}
          />
        )}
      </Tabs>
    </div>
  );
}
