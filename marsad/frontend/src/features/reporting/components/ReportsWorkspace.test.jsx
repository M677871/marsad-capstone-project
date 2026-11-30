import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { BRANDING, INSTRUCTOR_ME, mockApi, renderApp, sisSession } from '../../../test/utils.jsx';

const SEMESTER = { id: 'sem-1', name: 'Fall 2026', start_date: '2026-09-01', end_date: '2027-01-15' };
const COURSE = { id: 'c-1', sis_course_id: 'C1', course_code: 'CSIS222', course_name: 'Data Structures' };
const THRESHOLDS = { warning: 1, drop: 2, re_ask: 1, is_default: false };

function student(overrides) {
  return {
    student_id: 'st-1',
    student_number: 'S001',
    name: 'Sara Nassar',
    section_id: 'sec-a',
    section_name: 'A',
    enrollment_status: 'enrolled',
    dropped_at: null,
    sessions_attended: 1,
    absences: 0,
    occasions: 1,
    attendance_rate: 1,
    threshold_status: 'ok',
    warning_sent_at: null,
    drop_prompt_status: null,
    drop_prompt_raised_at: null,
    drop_decided_at: null,
    drop_decided_by_name: null,
    drop_prompts: 0,
    exam_absences: 0,
    flags: 0,
    flags_unreviewed: 0,
    last_seen: '2026-09-21T05:31:00Z',
    ...overrides,
  };
}

const SARA = student({});
const KARIM = student({
  student_id: 'st-2',
  student_number: 'S002',
  name: 'Karim Aoun',
  sessions_attended: 0,
  absences: 2,
  occasions: 2,
  attendance_rate: 0,
  threshold_status: 'drop',
  warning_sent_at: '2026-09-21T06:30:00Z',
  drop_prompt_status: 'pending',
  drop_prompt_raised_at: '2026-09-21T07:00:00Z',
  drop_prompts: 1,
  exam_absences: 1,
  last_seen: null,
});

const FINALIZED = {
  session_id: 'sess-1',
  session_date: '2026-09-21',
  start_time: '2026-09-21T05:00:00Z',
  end_time: '2026-09-21T06:30:00Z',
  status: 'finalized',
  finalized: true,
  source: 'schedule',
  section_ids: ['sec-a'],
  section_names: ['A'],
};
const DRAFT = { ...FINALIZED, session_id: 'sess-2', session_date: '2026-09-28', start_time: '2026-09-28T05:00:00Z', end_time: '2026-09-28T06:30:00Z', status: 'active', finalized: false };

const AI_PRESENT = {
  status: 'present',
  overridden: false,
  review_status: 'unreviewed',
  marked_by: 'ai',
  marked_by_name: null,
  confidence: 0.91,
  timestamp: '2026-09-21T05:31:00Z',
};
const FINALIZE_ABSENT = {
  status: 'absent',
  overridden: false,
  review_status: 'confirmed',
  marked_by: 'instructor',
  marked_by_name: 'Ian One',
  confidence: null,
  timestamp: '2026-09-21T06:30:00Z',
};

const MATRIX = {
  sessions: [FINALIZED, DRAFT],
  rows: [
    { student: KARIM, cells: [FINALIZE_ABSENT, null], in_session: [true, true] },
    { student: SARA, cells: [AI_PRESENT, { ...AI_PRESENT, timestamp: '2026-09-28T05:30:00Z' }], in_session: [true, true] },
  ],
  total: 2,
  page: 1,
  page_size: 25,
  thresholds: THRESHOLDS,
};

const DETAIL = {
  student: KARIM,
  thresholds: THRESHOLDS,
  count_at_last_no: null,
  timeline: [{ session: FINALIZED, cell: FINALIZE_ABSENT }],
  prompts: [
    {
      id: 'p-1',
      status: 'pending',
      absence_count: 2,
      created_at: '2026-09-21T07:00:00Z',
      decided_at: null,
      decided_by_name: null,
      reason: null,
      last_error: null,
    },
  ],
  notifications: [
    {
      id: 'n-1',
      type: 'absence_warning',
      channel: 'whatsapp',
      status: 'failed',
      recipient_type: 'student',
      created_at: '2026-09-21T06:30:00Z',
      sent_at: null,
      error: 'whatsapp is not configured',
    },
  ],
  exams: [
    {
      exam_id: 'ex-1',
      start_time: '2026-09-21T09:00:00Z',
      exam_status: 'ended',
      result: 'absent',
      first_detected_at: null,
      confidence: null,
      events: [],
    },
  ],
  overrides: [],
};

const SESSION_ROW = {
  session: FINALIZED,
  present: 1,
  absent: 1,
  started_by_name: 'Ian One',
  finalized_at: '2026-09-21T06:35:00Z',
  finalized_by_name: 'Ian One',
};

const routes = (extra = {}) => ({
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/dashboard/today': [200, { sessions: [] }],
  'GET /api/drop-prompts': [200, []],
  'GET /api/reports/history': [200, { semesters: [{ semester: SEMESTER, courses: [COURSE] }] }],
  'GET /api/reports/sections': [200, { sections: [{ id: 'sec-a', section_name: 'A' }, { id: 'sec-b', section_name: 'B' }] }],
  'GET /api/reports/semester': [200, { course: COURSE, semester: SEMESTER, rows: [], students_considered: 2 }],
  'GET /api/reports/daily': [200, { course: COURSE, date: '2026-09-21', absences: [], sessions_finalized: 0, sessions_awaiting_finalization: 0 }],
  'GET /api/reports/overview': [
    200,
    {
      students: 2,
      dropped_students: 0,
      sessions_finalized: 1,
      sessions_unfinalized: 1,
      exams: 1,
      attendance_rate: 0.5,
      records_settled: 2,
      at_or_above_warning: 1,
      at_or_above_drop: 1,
      pending_drop_decisions: 1,
      failed_drop_decisions: 0,
      events_awaiting_review: 0,
      thresholds: THRESHOLDS,
    },
  ],
  'GET /api/reports/matrix': [200, MATRIX],
  'GET /api/reports/students': [200, { rows: [KARIM, SARA], total: 2, page: 1, page_size: 25, thresholds: THRESHOLDS }],
  'GET /api/reports/students/st-2': [200, DETAIL],
  'GET /api/reports/sessions': [200, { rows: [SESSION_ROW], total: 1, page: 1, page_size: 25 }],
  'GET /api/reports/sessions/sess-1/students': [
    200,
    {
      session: SESSION_ROW,
      rows: [
        { student_id: 'st-1', student_number: 'S001', name: 'Sara Nassar', section_name: 'A', cell: AI_PRESENT },
        { student_id: 'st-2', student_number: 'S002', name: 'Karim Aoun', section_name: 'A', cell: FINALIZE_ABSENT },
      ],
      total: 2,
      page: 1,
      page_size: 25,
    },
  ],
  'GET /api/reports/export/students': [200, { file: 'csv' }],
  ...extra,
});

const callsTo = (calls, path) => calls.filter((call) => call.path === path);

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:report');
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('the report workspace', () => {
  it('opens straight onto a bookmarked view', async () => {
    const { calls } = mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&section=sec-a&tab=matrix', { session: sisSession });

    expect(await screen.findByRole('tab', { name: 'Attendance Matrix' })).toHaveAttribute('aria-selected', 'true');
    await screen.findByRole('table', { name: 'Attendance matrix' });
    const [request] = callsTo(calls, '/api/reports/matrix');
    expect(request.search).toContain('course_id=c-1');
    expect(request.search).toContain('section_id=sec-a');
  });

  // An address can name a course this user cannot see: an old tab, the Back button after another
  // user signed out, a colleague's link. The filter then shows the user's own first course, so
  // every request must ask for that one, not the course in the address (which answers 404).
  it('replaces a course the user cannot see with the one the filter shows', async () => {
    const { calls } = mockApi(routes());
    renderApp('/reports?semester=sem-1&course=someone-elses', { session: sisSession });

    await screen.findByRole('region', { name: 'Summary' });
    const asked = calls.filter((c) => c.path.startsWith('/api/reports/') && c.path !== '/api/reports/history');
    expect(asked.length).toBeGreaterThan(0);
    expect(asked.filter((c) => c.search.includes('someone-elses'))).toEqual([]);
    expect(callsTo(calls, '/api/reports/overview').at(-1).search).toContain('course_id=c-1');
  });

  it('replaces a semester the user has no courses in, and its course with it', async () => {
    const { calls } = mockApi(routes());
    renderApp('/reports?semester=another-semester&course=another-course', { session: sisSession });

    await screen.findByRole('region', { name: 'Summary' });
    const asked = calls.filter((c) => c.path.startsWith('/api/reports/') && c.path !== '/api/reports/history');
    expect(asked.filter((c) => /another-(semester|course)/.test(c.search))).toEqual([]);
    const overview = callsTo(calls, '/api/reports/overview').at(-1).search;
    expect(overview).toContain('semester_id=sem-1');
    expect(overview).toContain('course_id=c-1');
  });

  it('shows the overview tiles with the thresholds they count against', async () => {
    mockApi(routes());
    renderApp('/reports', { session: sisSession });
    const summary = await screen.findByRole('region', { name: 'Summary' });
    expect(within(summary).getByText(/warning at 1, drop at 2/)).toBeInTheDocument();
    const standing = await screen.findByRole('figure', { name: 'Students by absence standing' });
    expect(within(standing).getByText('At or above drop')).toBeInTheDocument();
    expect(within(standing).getByText('Below warning')).toBeInTheDocument();
  });

  it('marks every matrix cell with a symbol and words, and explains it on focus', async () => {
    mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&tab=matrix', { session: sisSession });
    const matrix = await screen.findByRole('table', { name: 'Attendance matrix' });

    expect(await within(matrix).findByText('Draft')).toBeInTheDocument();
    const present = within(matrix).getAllByRole('button', { name: /Sara Nassar, .*: Present/ })[0];
    const absent = within(matrix).getByRole('button', { name: /Karim Aoun, .*: Absent/ });
    expect(absent).toHaveClass('absent');
    expect(within(matrix).getByRole('button', { name: /Karim Aoun, .*: Not seen yet \(draft\)/ })).toBeInTheDocument();

    fireEvent.focus(present);
    const tip = await screen.findByRole('tooltip');
    expect(tip).toHaveTextContent('Confidence 91%');
    expect(tip).toHaveTextContent('Marked by AI');
    expect(present).toHaveAttribute('aria-describedby', tip.id);
    fireEvent.blur(present);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();

    const karim = within(matrix).getByRole('row', { name: /Karim Aoun/ });
    expect(within(karim).getByText('At drop threshold')).toBeInTheDocument();
  });

  it('keeps the tooltip of the cell in focus when the mouse leaves another one', async () => {
    mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&tab=matrix', { session: sisSession });
    const matrix = await screen.findByRole('table', { name: 'Attendance matrix' });
    const sara = (await within(matrix).findAllByRole('button', { name: /Sara Nassar, .*: Present/ }))[0];
    const karim = within(matrix).getByRole('button', { name: /Karim Aoun, .*: Absent/ });

    fireEvent.mouseEnter(sara);
    fireEvent.focus(karim);
    fireEvent.mouseLeave(sara);

    const tip = screen.getByRole('tooltip');
    expect(tip).toHaveTextContent('Absent');
    expect(tip).toHaveTextContent('Marked by Instructor (Ian One)');
    expect(karim).toHaveAttribute('aria-describedby', tip.id);
  });

  it('sorts and searches on the server, not in the browser', async () => {
    const { calls } = mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&tab=students', { session: sisSession });
    const user = userEvent.setup();
    const table = await screen.findByRole('table', { name: 'Students' });

    await user.click(within(table).getByRole('button', { name: /Absences/ }));
    await waitFor(() =>
      expect(callsTo(calls, '/api/reports/students').some((c) => c.search.includes('sort=absences&dir=asc'))).toBe(true),
    );
    expect(within(table).getByRole('columnheader', { name: /Absences/ })).toHaveAttribute('aria-sort', 'ascending');

    await user.type(screen.getByRole('searchbox', { name: 'Search students' }), 'karim');
    await waitFor(() =>
      expect(callsTo(calls, '/api/reports/students').some((c) => c.search.includes('q=karim'))).toBe(true),
    );
  });

  it('drills into a student and shows their whole record', async () => {
    mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&tab=students', { session: sisSession });
    const user = userEvent.setup();
    const table = await screen.findByRole('table', { name: 'Students' });

    const studentButton = await within(table).findByRole('button', { name: 'Karim Aoun' });
    await user.click(studentButton);
    const drawer = await screen.findByRole('dialog', { name: 'Karim Aoun (S002)' });
    expect(within(drawer).getByRole('table', { name: 'Attendance timeline' })).toBeInTheDocument();
    expect(within(within(drawer).getByRole('table', { name: 'Drop decisions' })).getByText('Awaiting decision')).toBeInTheDocument();
    const notices = within(drawer).getByRole('table', { name: 'Notices' });
    expect(within(notices).getByText('failed')).toBeInTheDocument();
    expect(within(drawer).getByText('Nothing was changed by hand.')).toBeInTheDocument();

    fireEvent(drawer, new Event('cancel', { cancelable: true }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(studentButton).toHaveFocus();
  });

  it('exports the view on screen through the server, visible columns only', async () => {
    const { calls } = mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&tab=students', { session: sisSession });
    const user = userEvent.setup();
    await screen.findByRole('table', { name: 'Students' });

    await user.click(screen.getByText('Columns'));
    await user.click(screen.getByRole('checkbox', { name: 'Last seen' }));
    await user.click(screen.getByRole('button', { name: 'Export CSV' }));

    await waitFor(() => expect(callsTo(calls, '/api/reports/export/students')).toHaveLength(1));
    const [request] = callsTo(calls, '/api/reports/export/students');
    const query = new URLSearchParams(request.search);
    expect(query.get('format')).toBe('csv');
    expect(query.get('course_id')).toBe('c-1');
    expect(query.get('columns').split(',')).toContain('absences');
    expect(query.get('columns').split(',')).not.toContain('last_seen');
    expect(request.headers.Authorization).toMatch(/^Bearer /);
    expect(HTMLAnchorElement.prototype.click).toHaveBeenCalled();
  });

  it('opens one attendance session in full', async () => {
    mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&tab=sessions', { session: sisSession });
    const user = userEvent.setup();
    const sessions = await screen.findByRole('table', { name: 'Sessions' });

    await user.click(await within(sessions).findByRole('button', { name: 'View register' }));
    const register = await screen.findByRole('table', { name: 'Session register' });
    expect(await within(register).findByRole('row', { name: /Karim Aoun/ })).toHaveTextContent('Absent');
    expect(within(register).getByRole('row', { name: /Sara Nassar/ })).toHaveTextContent('AI');
  });

  it('opens the register on a page of its own, and Back returns to the sessions as left', async () => {
    mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1&tab=sessions', { session: sisSession });
    const user = userEvent.setup();
    const sessions = await screen.findByRole('table', { name: 'Sessions' });
    await user.selectOptions(screen.getByRole('combobox', { name: 'Session status' }), 'finalized');

    await user.click(await within(sessions).findByRole('button', { name: 'View register' }));
    expect(await screen.findByRole('table', { name: 'Session register' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Session register' })).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Sessions' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Back to Reports' }));
    expect(await screen.findByRole('table', { name: 'Sessions' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Sessions' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('combobox', { name: 'Session status' })).toHaveValue('finalized');
    expect(screen.queryByRole('table', { name: 'Session register' })).not.toBeInTheDocument();
  });

  it('keeps the filters as you move between tabs', async () => {
    const { calls } = mockApi(routes());
    renderApp('/reports?semester=sem-1&course=c-1', { session: sisSession });
    const user = userEvent.setup();

    const section = await screen.findByRole('combobox', { name: 'Section' });
    await within(section).findByRole('option', { name: 'B' });
    await user.selectOptions(section, 'sec-b');
    await user.click(screen.getByRole('tab', { name: 'Students' }));
    await screen.findByRole('table', { name: 'Students' });

    const asked = callsTo(calls, '/api/reports/students');
    expect(asked.at(-1).search).toContain('section_id=sec-b');
    expect(screen.getByRole('combobox', { name: 'Section' })).toHaveValue('sec-b');
  });
});
