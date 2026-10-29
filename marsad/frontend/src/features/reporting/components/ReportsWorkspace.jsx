import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';

import ExamsTab from './ExamsTab.jsx';
import FilterBar from './FilterBar.jsx';
import MatrixTab from './MatrixTab.jsx';
import OverviewTab from './OverviewTab.jsx';
import SessionsTab from './SessionsTab.jsx';
import StudentsTab from './StudentsTab.jsx';
import Tabs from './Tabs.jsx';
import { useHistoryIndex } from '../services/reporting.service.js';
import { TABS, dateRangeProblem, hasScope, readFilters, readTab, withChanges } from '../utils/filters.js';
import { initialTable } from '../utils/table.js';
import '../styles/reports.css';

/**
 * The report workspace (spec §4.7, pulled and never pushed): Semester → Course → Section, then
 * Overview, Attendance Matrix, Students, Exams and Sessions. The filters, the tab and whatever
 * is open live in the URL, so a view can be bookmarked or shared with someone who may see it.
 */
export default function ReportsWorkspace() {
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);
  const tab = readTab(params);
  const index = useHistoryIndex();

  const update = useCallback(
    (patch, { replace = false } = {}) => setParams((current) => withChanges(current, patch), { replace }),
    [setParams],
  );

  // With nothing chosen yet, open on the first semester and course, written into the URL so the
  // view is bookmarkable from the start.
  const scoped = hasScope(filters);
  useEffect(() => {
    const semesters = index.data?.semesters ?? [];
    if (scoped || semesters.length === 0) return;
    const semester = semesters.find((s) => s.semester.id === filters.semester) ?? semesters[0];
    const course = semester.courses.find((c) => c.id === filters.course) ?? semester.courses[0];
    if (course) {
      update({ semester: semester.semester.id, course: course.id }, { replace: true });
    }
  }, [scoped, filters.semester, filters.course, index.data, update]);

  // Each tab keeps its own sort, page, search and column choices while you move between tabs.
  const [tables, setTables] = useState(() => ({
    matrix: initialTable(),
    students: initialTable(),
    exams: initialTable(),
    sessions: initialTable(),
  }));
  const tableFor = (key) => [tables[key], (next) => setTables((all) => ({ ...all, [key]: next }))];

  const problem = dateRangeProblem(filters);
  const ready = hasScope(filters) && !problem;

  return (
    <main className="content reports-workspace">
      <h1>Reports</h1>
      <p className="meta">
        Read whenever you want them. Nothing here is emailed or sent on — warning letters and
        exam-absence notices are the separate thing that goes out on its own.
      </p>

      <FilterBar index={index} filters={filters} onChange={update} />
      {problem && (
        <p role="alert" className="error">
          {problem}
        </p>
      )}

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
          <ExamsTab
            filters={filters}
            table={tableFor('exams')}
            openExam={params.get('exam')}
            onOpenExam={(id) => update({ exam: id })}
          />
        )}
        {ready && tab === 'sessions' && (
          <SessionsTab
            filters={filters}
            table={tableFor('sessions')}
            openSession={params.get('session')}
            onOpenSession={(id) => update({ session: id })}
          />
        )}
      </Tabs>
    </main>
  );
}
