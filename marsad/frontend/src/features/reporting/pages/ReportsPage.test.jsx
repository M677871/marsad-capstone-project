import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import {
  BRANDING,
  INSTRUCTOR_ME,
  STUDENT_ME,
  mockApi,
  renderApp,
  sisSession,
} from '../../../test/utils.jsx';
import { shiftDay, todayIn } from '../utils/present.js';

const SEMESTER = { id: 'sem-1', name: 'Fall 2026', start_date: '2026-09-01', end_date: '2027-01-15' };
const COURSE = { id: 'c-1', sis_course_id: 'C1', course_code: 'CSIS222', course_name: 'Data Structures' };

const HISTORY_INDEX = { semesters: [{ semester: SEMESTER, courses: [COURSE] }] };

const SEMESTER_SUMMARY = {
  course: COURSE,
  semester: SEMESTER,
  students_considered: 5,
  rows: [
    {
      student_id: 'st-2',
      name: 'Karim Aoun',
      student_number: 'S002',
      absences: 3,
      occasions: 6,
      attendance_rate: 0.5,
    },
  ],
};

const DIGEST = {
  course: COURSE,
  date: '2026-09-21',
  sessions_finalized: 1,
  sessions_awaiting_finalization: 0,
  absences: [
    {
      student_id: 'st-2',
      name: 'Karim Aoun',
      student_number: 'S002',
      section_id: 's-1',
      session_id: 'sess-1',
      start_time: '2026-09-21T05:00:00Z',
      marked_by: 'instructor:USR-I1',
    },
  ],
};

const COURSE_HISTORY = {
  course: COURSE,
  semester: SEMESTER,
  exams: [
    {
      id: 'ex-1',
      start_time: '2026-09-21T09:00:00Z',
      ended_at: '2026-09-21T11:00:00Z',
      status: 'ended',
      present_count: 4,
      absent_count: 1,
      flagged_count: 1,
    },
  ],
  sessions: [
    {
      id: 'sess-1',
      session_date: '2026-09-21',
      start_time: '2026-09-21T05:00:00Z',
      status: 'finalized',
      present_count: 4,
      absent_count: 1,
    },
  ],
};

const OVERVIEW = {
  students: 5,
  dropped_students: 0,
  sessions_finalized: 1,
  sessions_unfinalized: 0,
  exams: 1,
  attendance_rate: 0.8,
  records_settled: 5,
  at_or_above_warning: 1,
  at_or_above_drop: 0,
  pending_drop_decisions: 0,
  failed_drop_decisions: 0,
  events_awaiting_review: 1,
  thresholds: { warning: 3, drop: 6, re_ask: 1, is_default: true },
};

const EXAM_ROW = {
  exam_id: 'ex-1',
  start_time: '2026-09-21T09:00:00Z',
  scheduled_end: '2026-09-21T11:00:00Z',
  ended_at: '2026-09-21T11:00:00Z',
  status: 'ended',
  section_names: ['A'],
  roster: 2,
  present: 1,
  absent: 1,
  pending: 0,
  flagged_students: 1,
  events: 1,
  events_unreviewed: 1,
  provisional: false,
};

const FLAG = {
  id: 'ev-1',
  event_type: 'phone_detected',
  timestamp: '2026-09-21T09:40:00Z',
  ended_at: null,
  confidence: 0.77,
  review_status: 'unreviewed',
  camera_id: 'user:USR-I1',
  camera_label: null,
  reviewed_by_name: null,
  reviewed_at: null,
};

const EXAM_REGISTER = [
  {
    student_id: 'st-1',
    student_number: 'S001',
    name: 'Sara Nassar',
    section_name: 'A',
    result: 'present',
    arrival: '2026-09-21T09:03:00Z',
    confidence: 0.91,
    seat_zone: null,
    cameras: ['user:USR-I1'],
    flag_count: 1,
    flag_types: ['phone_detected'],
    unreviewed: 1,
    confirmed: 0,
    dismissed: 0,
    events: [FLAG],
  },
  {
    student_id: 'st-2',
    student_number: 'S002',
    name: 'Karim Aoun',
    section_name: 'A',
    result: 'absent',
    arrival: null,
    confidence: null,
    seat_zone: null,
    cameras: [],
    flag_count: 0,
    flag_types: [],
    unreviewed: 0,
    confirmed: 0,
    dismissed: 0,
    events: [],
  },
];

function examStudents({ provisional = false, flagged = true, unattributed = [] } = {}) {
  return ({ url }) => {
    const group = url.searchParams.get('group') ?? 'all';
    const register = EXAM_REGISTER.map((row) =>
      flagged ? row : { ...row, flag_count: 0, flag_types: [], unreviewed: 0, events: [] },
    );
    const rows =
      group === 'all'
        ? register
        : group === 'flagged'
          ? register.filter((row) => row.flag_count > 0)
          : register.filter((row) => row.result === group);
    return [
      200,
      {
        exam: { ...EXAM_ROW, provisional },
        groups: {
          all: register.length,
          present: 1,
          absent: 1,
          flagged: register.filter((row) => row.flag_count > 0).length,
        },
        unattributed,
        rows,
        total: rows.length,
        page: 1,
        page_size: 25,
      },
    ];
  };
}

const STUDENT_RECORDS = {
  courses: [
    { course: COURSE, semester: SEMESTER, absences: 2, occasions: 8, attendance_rate: 0.75 },
  ],
  sessions: [
    {
      session_id: 'sess-1',
      course_code: 'CSIS222',
      session_date: '2026-09-21',
      start_time: '2026-09-21T05:00:00Z',
      status: 'absent',
    },
  ],
  exams: [],
};

const base = (extra = {}) => ({
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/dashboard/today': [200, { sessions: [] }],
  'GET /api/drop-prompts': [200, []],
  'GET /api/reports/history': [200, HISTORY_INDEX],
  'GET /api/reports/semester': [200, SEMESTER_SUMMARY],
  'GET /api/reports/daily': [200, DIGEST],
  'GET /api/reports/history/course': [200, COURSE_HISTORY],
  'GET /api/reports/overview': [200, OVERVIEW],
  'GET /api/reports/sections': [200, { sections: [{ id: 's-1', section_name: 'A' }] }],
  'GET /api/reports/exams': [200, { rows: [EXAM_ROW], total: 1, page: 1, page_size: 25 }],
  'GET /api/reports/exams/ex-1/students': examStudents(),
  ...extra,
});

describe('reports', () => {
  it('offers the semester then course drill-down the spec asks for', async () => {
    mockApi(base());
    renderApp('/reports', { session: sisSession });

    const semester = await screen.findByLabelText('Semester');
    await within(semester).findByRole('option', { name: 'Fall 2026' });
    const course = screen.getByLabelText('Course');
    expect(within(course).getByRole('option', { name: /CSIS222/ })).toBeInTheDocument();
  });

  it('lists only students with an absence, with their count and rate', async () => {
    mockApi(base());
    renderApp('/reports', { session: sisSession });

    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Table' }));
    const table = await screen.findByRole('table', { name: 'Absences this semester' });
    const row = within(table).getByRole('row', { name: /Karim Aoun/ });
    expect(within(row).getByText('3')).toBeInTheDocument();
    expect(within(row).getByText('50%')).toBeInTheDocument();
  });

  it('says each student’s standing in words in the absences table', async () => {
    mockApi(base());
    renderApp('/reports', { session: sisSession });

    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Table' }));
    const table = await screen.findByRole('table', { name: 'Absences this semester' });
    expect(within(table).getByRole('columnheader', { name: 'Standing' })).toBeInTheDocument();
    const row = within(table).getByRole('row', { name: /Karim Aoun/ });
    expect(within(row).getByText('At warning')).toBeInTheDocument();
  });

  it('starts the single day on today in the university’s timezone and steps through days', async () => {
    const { calls } = mockApi(base());
    renderApp('/reports', { session: sisSession });
    const user = userEvent.setup();
    const today = todayIn(INSTRUCTOR_ME.university.timezone);
    const yesterday = shiftDay(today, -1);

    const input = await screen.findByLabelText('Date');
    expect(input).toHaveValue(today);
    expect(screen.getByRole('button', { name: 'Next day' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Today' })).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'Previous day' }));
    expect(input).toHaveValue(yesterday);
    await waitFor(() =>
      expect(calls.some((c) => c.path === '/api/reports/daily' && c.search.includes(`date=${yesterday}`))).toBe(true),
    );
    expect(screen.getByRole('button', { name: 'Next day' })).toBeEnabled();

    await user.click(screen.getByRole('button', { name: 'Today' }));
    expect(input).toHaveValue(today);
  });

  it('spells out the chosen day and counts its absences', async () => {
    mockApi(base());
    renderApp('/reports', { session: sisSession });
    expect(await screen.findByText(/1 absence across 1 finalized session$/)).toBeInTheDocument();
  });

  it('says a day is incomplete when a session is still unfinalized', async () => {
    mockApi(
      base({
        'GET /api/reports/daily': [
          200,
          { ...DIGEST, absences: [], sessions_finalized: 0, sessions_awaiting_finalization: 2 },
        ],
      }),
    );
    renderApp('/reports', { session: sisSession });

    const alert = await screen.findByText(/have not been finalized/);
    expect(alert).toBeInTheDocument();
    expect(screen.queryByText('Nobody was absent that day.')).not.toBeInTheDocument();
  });

  it('distinguishes a finalized quiet day from an unfinished one', async () => {
    mockApi(
      base({
        'GET /api/reports/daily': [
          200,
          { ...DIGEST, absences: [], sessions_finalized: 1, sessions_awaiting_finalization: 0 },
        ],
      }),
    );
    renderApp('/reports', { session: sisSession });
    expect(await screen.findByText('Nobody was absent that day.')).toBeInTheDocument();
  });

  it('opens a past exam report with the three lists', async () => {
    mockApi(base());
    renderApp('/reports', { session: sisSession });
    const user = userEvent.setup();

    await user.click(await screen.findByRole('tab', { name: 'Exams' }));
    const exams = await screen.findByRole('table', { name: 'Past exams' });
    await user.click(within(exams).getByRole('button', { name: 'Open report' }));

    expect(await screen.findByRole('table', { name: 'Present at the exam' })).toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Absent from the exam' })).toBeInTheDocument();
    const flagged = screen.getByRole('table', { name: 'Flagged for review' });
    expect(within(flagged).getByText('Phone')).toBeInTheDocument();
    expect(within(flagged).getByText('unreviewed')).toBeInTheDocument();
  });

  it('opens the exam report on a page of its own, and Back returns to the exams as left', async () => {
    const { calls } = mockApi(base());
    renderApp('/reports', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('tab', { name: 'Exams' }));
    const exams = await screen.findByRole('table', { name: 'Past exams' });
    await user.type(screen.getByRole('searchbox', { name: 'Search exams' }), 'Sep');
    await waitFor(() =>
      expect(calls.some((c) => c.path === '/api/reports/exams' && c.search.includes('q=Sep'))).toBe(true),
    );
    await user.click(within(exams).getByRole('button', { name: 'Open report' }));

    expect(await screen.findByRole('table', { name: 'Present at the exam' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Exam report' })).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Past exams' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Exams' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Back to Reports' }));
    expect(await screen.findByRole('table', { name: 'Past exams' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Exams' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('searchbox', { name: 'Search exams' })).toHaveValue('Sep');
    expect(screen.queryByRole('table', { name: 'Present at the exam' })).not.toBeInTheDocument();
  });

  it('opens an exam report from its address, and Back goes to that course’s exams', async () => {
    mockApi(base());
    renderApp('/reports/exams/ex-1?semester=sem-1&course=c-1&tab=exams', { session: sisSession });
    const user = userEvent.setup();

    expect(await screen.findByRole('table', { name: 'Present at the exam' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Back to Reports' }));
    expect(await screen.findByRole('table', { name: 'Past exams' })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Course' })).toHaveValue('c-1');
  });

  it('sends an older …&exam= address to the exam report page', async () => {
    mockApi(base());
    renderApp('/reports?semester=sem-1&course=c-1&tab=exams&exam=ex-1', { session: sisSession });

    expect(await screen.findByRole('table', { name: 'Present at the exam' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Back to Reports' })).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Past exams' })).not.toBeInTheDocument();
  });

  it('presents a flag as something to look at, not a verdict', async () => {
    mockApi(base());
    renderApp('/reports', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('tab', { name: 'Exams' }));
    const exams = await screen.findByRole('table', { name: 'Past exams' });
    await user.click(within(exams).getByRole('button', { name: 'Open report' }));
    await screen.findByRole('table', { name: 'Flagged for review' });

    expect(document.body.textContent).not.toMatch(/cheat|violation|caught|guilty/i);
  });

  it('warns that a running exam has not settled its register', async () => {
    mockApi(base({ 'GET /api/reports/exams/ex-1/students': examStudents({ provisional: true }) }));
    renderApp('/reports', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('tab', { name: 'Exams' }));
    const exams = await screen.findByRole('table', { name: 'Past exams' });
    await user.click(within(exams).getByRole('button', { name: 'Open report' }));

    expect(await screen.findByText(/register is not settled/)).toBeInTheDocument();
  });

  it('shows detections that could not be tied to a seat', async () => {
    mockApi(
      base({
        'GET /api/reports/exams/ex-1/students': examStudents({
          flagged: false,
          unattributed: [
            {
              id: 'ev-2',
              event_type: 'multiple_persons',
              timestamp: '2026-09-21T09:50:00Z',
              confidence: 0.6,
              review_status: 'unreviewed',
              camera_id: 'paired:back',
              camera_label: null,
              ended_at: null,
              reviewed_by_name: null,
              reviewed_at: null,
            },
          ],
        }),
      }),
    );
    renderApp('/reports', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('tab', { name: 'Exams' }));
    const exams = await screen.findByRole('table', { name: 'Past exams' });
    await user.click(within(exams).getByRole('button', { name: 'Open report' }));

    const table = await screen.findByRole('table', { name: 'Not tied to a seat' });
    expect(within(table).getByText('paired:back')).toBeInTheDocument();
    expect(screen.getByText(/could not place them in a seat/)).toBeInTheDocument();
  });

  it('tells the instructor nothing is emailed from here', async () => {
    mockApi(base());
    renderApp('/reports', { session: sisSession });
    expect(await screen.findByText(/Nothing here is emailed/)).toBeInTheDocument();
  });
});

describe("a student's own record", () => {
  const studentRoutes = {
    'GET /api/me': [200, STUDENT_ME],
    'GET /api/branding': [200, BRANDING],
    'GET /api/dashboard/today': [200, { sessions: [] }],
    'GET /api/me/records': [200, STUDENT_RECORDS],
  };

  it('shows their own totals', async () => {
    mockApi(studentRoutes);
    renderApp('/reports', { session: sisSession });

    expect(await screen.findByRole('heading', { name: 'My attendance' })).toBeInTheDocument();
    const table = await screen.findByRole('table', { name: 'My courses' });
    const row = within(table).getByRole('row', { name: /CSIS222/ });
    expect(within(row).getByText('2')).toBeInTheDocument();
    expect(within(row).getByText('75%')).toBeInTheDocument();
  });

  it('never asks for another student and never sees a course-wide report', async () => {
    const { calls } = mockApi(studentRoutes);
    renderApp('/reports', { session: sisSession });
    await screen.findByRole('table', { name: 'My courses' });

    const paths = calls.map((call) => call.path);
    expect(paths).toContain('/api/me/records');
    expect(paths.some((path) => path.startsWith('/api/reports/'))).toBe(false);
  });

  it('says that only finalized sessions appear', async () => {
    mockApi(studentRoutes);
    renderApp('/reports', { session: sisSession });
    expect(
      await screen.findByText(/Only sessions your instructor has finalized appear/),
    ).toBeInTheDocument();
  });
});
