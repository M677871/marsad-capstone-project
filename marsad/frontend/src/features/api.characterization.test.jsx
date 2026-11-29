import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App.jsx';
import { AuthProvider } from '../shared/auth/AuthContext.jsx';
import {
  BRANDING,
  DIRECTOR_ME,
  INSTRUCTOR_ME,
  SESSION,
  SESSION_KEY,
  STUDENT_ME,
  adminSession,
  mockApi,
  sisSession,
} from '../test/utils.jsx';

function renderPage(path, session) {
  if (session) sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={client}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return client;
}

function line({ method, path, search, headers, body, form }) {
  const parts = [`${method} ${path}${search}`, headers.Authorization ?? 'no token'];
  if (body !== undefined) parts.push(JSON.stringify(body));
  if (form) parts.push([...form.entries()].map(([name, file]) => `${name}=${file.name}`).join(' '));
  return parts.join(' | ');
}

// The header's flag counter (shared/api/flags.js) reads the exam lists on every teaching page
// (refetchInterval 60000 marks its observers). Its own test, 'the header's flag counter', pins
// those reads. Elsewhere they are left out, so each test still pins exactly its page's calls;
// the proctoring tests keep them (pinHeaderReads), because there they are the page's own reads too.
let pinHeaderReads = false;
const isHeaderRead = (call) =>
  call.method === 'GET' && /^\/api\/exams(\/awaiting-review|\/[^/]+)?$/.test(call.path);
const isHeaderObserver = (entry) => /^\["exams?"[^|]*\| enabled=[^|]* \| refetchInterval=60000 \|/.test(entry);
const pageCalls = (calls) => (pinHeaderReads ? calls : calls.filter((call) => !isHeaderRead(call)));

function cached(client) {
  const entries = allCached(client);
  return pinHeaderReads ? entries : entries.filter((entry) => !isHeaderObserver(entry));
}

function allCached(client) {
  return client
    .getQueryCache()
    .getAll()
    .flatMap((query) => {
      const key = JSON.stringify(query.queryKey);
      if (query.observers.length === 0) return [`${key} | unobserved`];
      return query.observers.map(({ options }) =>
        [
          key,
          `enabled=${options.enabled}`,
          `refetchInterval=${options.refetchInterval}`,
          `staleTime=${options.staleTime}`,
          `retry=${options.retry}`,
        ].join(' | '),
      );
    });
}

const same = (text) => text;

async function expectCalls(api, from, expected, normalize = same) {
  const made = () => pageCalls(api.calls.slice(from)).map(line).map(normalize);
  await waitFor(() => expect(made()).toEqual(expected));
  await act(() => new Promise((resolve) => setTimeout(resolve, 100)));
  expect(made()).toEqual(expected);
}

function expectCached(client, expected, normalize = same) {
  expect(cached(client).map(normalize)).toEqual(expected);
}

const COURSE = { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' };

const SECTIONS = [
  {
    id: 's-1',
    section_name: 'A',
    room: 'B201',
    course: COURSE,
    semester: { id: 'sem-1', name: 'Fall 2026' },
  },
];

const signedIn = (me) => ({
  'GET /api/me': [200, me],
  'GET /api/branding': [200, BRANDING],
});

const NO_SESSION = {
  now: '2026-09-26T09:00:00Z',
  timezone: 'Asia/Beirut',
  session: null,
  other_matches: 0,
};

const person = (id, name, number) => ({
  student_id: id,
  name,
  student_number: number,
  section_id: 's-1',
});

const LIVE = {
  session: {
    id: 'sess-1',
    status: 'active',
    source: 'schedule',
    course: COURSE,
    sections: [{ id: 's-1', section_name: 'A', room: 'B201' }],
    session_date: '2026-09-21',
    start_time: '2026-09-21T05:00:00Z',
    end_time: '2026-09-21T06:30:00Z',
    ended_at: null,
    finalized_at: null,
    present_count: 1,
    roster_count: 3,
    accepting_frames: true,
  },
  roster: [
    person('st-1', 'Sara Nassar', 'S001'),
    person('st-2', 'Omar Haddad', 'S002'),
    person('st-3', 'Lina Aoun', 'S003'),
  ],
  records: [
    {
      ...person('st-1', 'Sara Nassar', 'S001'),
      status: 'present',
      confidence: 0.91,
      marked_by: 'ai',
      review_status: 'unreviewed',
      timestamp: '2026-09-21T05:31:00Z',
    },
  ],
  suggestions: [
    {
      student_id: 'st-2',
      name: 'Omar Haddad',
      similarity: 0.42,
      sightings: 4,
      first_seen: '2026-09-21T05:31:00Z',
      last_seen: '2026-09-21T05:32:00Z',
    },
  ],
  not_yet_seen: [person('st-2', 'Omar Haddad', 'S002'), person('st-3', 'Lina Aoun', 'S003')],
  cameras: 0,
  frames_processed: 0,
};

const ADHOC = {
  id: 'a-1',
  course: COURSE,
  section: { id: 's-1', section_name: 'A', room: 'B201' },
  instructor: { id: 'i-1', name: 'Dr. Charbel Fakhri' },
  date: '2026-09-26',
  start_time: '10:00',
  end_time: '11:30',
  created_at: '2026-09-17T00:00:00Z',
};

const attendanceRoutes = (extra = {}) => ({
  ...signedIn(INSTRUCTOR_ME),
  'GET /api/attendance/current': [200, { now: '2026-09-21T05:30:00Z', session: SESSION, other_matches: 0 }],
  'GET /api/sections': [200, SECTIONS],
  'GET /api/adhoc-sessions': [200, []],
  'GET /api/attendance/pending-finalization': [200, []],
  'POST /api/attendance/sessions': [201, LIVE],
  'GET /api/attendance/sessions/sess-1': [200, LIVE],
  'POST /api/attendance/sessions/sess-1/suggestions/st-2': [200, {}],
  'POST /api/attendance/sessions/sess-1/records/st-1/confirm': [200, {}],
  'PATCH /api/attendance/sessions/sess-1/records/st-1': [200, {}],
  'PATCH /api/attendance/sessions/sess-1/records/st-3': [200, {}],
  'POST /api/attendance/sessions/sess-1/end': [200, {}],
  'POST /api/attendance/sessions/sess-1/finalize': [200, {}],
  ...extra,
});

const UNIVERSITY = {
  id: 'u-1',
  sis_university_id: 'U1',
  name: 'Demo University',
  timezone: 'Asia/Beirut',
  is_active: true,
  created_at: '2026-09-17T00:00:00Z',
  last_sync_attempt_at: '2026-09-17T00:00:00Z',
  last_synced_at: '2026-09-17T00:00:00Z',
  last_sync_status: 'ok',
  last_sync_error: null,
};

const CONFIG = {
  course: COURSE,
  warning_threshold: 3,
  drop_threshold: 6,
  re_ask_interval: 1,
  is_default: true,
  updated_by: null,
  updated_at: null,
};

const prompt = (id, studentId, name) => ({
  id,
  student_id: studentId,
  student_name: name,
  student_number: 'S00' + studentId.at(-1),
  course: COURSE,
  section_id: 's-1',
  section_name: 'A',
  absence_count: 6,
  status: 'pending',
  message: `${name} has reached 6 absences in Data Structures. Drop this student from the course?`,
  last_error: null,
  created_at: '2026-09-21T09:00:00Z',
});

const CHANNELS = [
  { name: 'email', configured: false, missing: 'SMTP_HOST, SMTP_FROM not set' },
  { name: 'whatsapp', configured: false, missing: 'TWILIO_ACCOUNT_SID not set' },
];

const enrollee = (id, name, number, photos) => ({
  student: { id, sis_student_id: id.toUpperCase(), name, student_number: number, email: `${id}@u.example` },
  photo_count: photos,
  model_version: photos ? 'c'.repeat(64) : null,
  matches_current_model: photos > 0,
});

const STUDENTS = {
  current_model_version: 'c'.repeat(64),
  stale_students: 0,
  students: [enrollee('st-1', 'Sara Nassar', 'S001', 0), enrollee('st-2', 'Omar Haddad', 'S002', 3)],
};

const jpeg = (name) => new File([new Uint8Array([1, 2, 3])], name, { type: 'image/jpeg' });

const EVENT = {
  id: 'ev-1',
  student_id: 'st-1',
  student_name: 'Sara Nassar',
  camera_id: 'front',
  event_type: 'phone_detected',
  confidence: 0.82,
  timestamp: '2026-09-21T09:30:00Z',
  ended_at: null,
  review_status: 'unreviewed',
  reviewed_by: null,
  reviewed_at: null,
  details: { held_seconds: 4.0 },
};

const EXAM = {
  exam: {
    id: 'exam-1',
    status: 'pre_attendance',
    courses: [COURSE],
    sections: [{ id: 's-1', section_name: 'A', room: 'B201' }],
    start_time: '2026-09-21T09:00:00Z',
    scheduled_end: '2026-09-21T11:00:00Z',
    grace_minutes: 15,
    grace_closes_at: '2026-09-21T09:15:00Z',
    pre_attendance_closed_at: null,
    ended_at: null,
    roster_count: 2,
    present_count: 1,
    absent_count: 0,
    pending_count: 1,
    accepting_frames: true,
  },
  students: [
    {
      student_id: 'st-1',
      name: 'Sara Nassar',
      student_number: 'S001',
      course: COURSE,
      section_id: 's-1',
      status: 'pending',
      first_detected_at: '2026-09-21T09:02:00Z',
      confidence: 0.91,
      notified_at: null,
    },
  ],
  events: [EVENT],
  cameras: [],
  frames_processed: 0,
};

const SEMESTER = { id: 'sem-1', name: 'Fall 2026', start_date: '2026-09-01', end_date: '2027-01-15' };
const REPORT_COURSE = { ...COURSE, sis_course_id: 'C1' };

const REPORT_ROUTES = {
  'GET /api/reports/history': [200, { semesters: [{ semester: SEMESTER, courses: [REPORT_COURSE] }] }],
  'GET /api/reports/overview': [
    200,
    {
      students: 5,
      dropped_students: 0,
      exams: 1,
      records_settled: 5,
      at_or_above_warning: 1,
      at_or_above_drop: 0,
      pending_drop_decisions: 0,
      failed_drop_decisions: 0,
      events_awaiting_review: 1,
      thresholds: { warning: 3, drop: 6, re_ask: 1, is_default: true },
    },
  ],
  'GET /api/reports/sections': [200, { sections: [{ id: 's-1', section_name: 'A' }] }],
  'GET /api/reports/semester': [
    200,
    {
      course: REPORT_COURSE,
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
    },
  ],
  'GET /api/reports/daily': [
    200,
    {
      course: REPORT_COURSE,
      date: '2026-09-21',
      sessions_finalized: 1,
      sessions_awaiting_finalization: 0,
      absences: [],
    },
  ],
};

const MY_RECORDS = {
  student: { id: 'st-1', name: 'Sara Nassar', student_number: 'S1' },
  courses: [{ course: REPORT_COURSE, semester: SEMESTER, absences: 2, occasions: 8, attendance_rate: 0.75 }],
  sessions: [],
  exams: [],
};

describe('the admin console', () => {
  it('lists, syncs, deactivates and onboards universities with the admin token', async () => {
    const api = mockApi({
      'GET /api/admin/universities': [200, [UNIVERSITY]],
      'POST /api/admin/universities/u-1/sync': [200, UNIVERSITY],
      'PATCH /api/admin/universities/u-1': [200, { ...UNIVERSITY, is_active: false }],
      'POST /api/admin/universities': [201, { university: UNIVERSITY, sync: { status: 'ok' } }],
    });
    const client = renderPage('/admin', adminSession);
    const user = userEvent.setup();
    await screen.findByRole('button', { name: 'Sync now' });
    // The console's shell also asks who is signed in (its header shows the name).
    await expectCalls(api, 0, [
      'GET /api/admin/universities | Bearer admin-token',
      'GET /api/admin/account | Bearer admin-token',
    ]);
    expectCached(client, [
      '["admin","account"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["admin","universities"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);

    let from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Sync now' }));
    await expectCalls(api, from, [
      'POST /api/admin/universities/u-1/sync | Bearer admin-token',
      'GET /api/admin/universities | Bearer admin-token',
    ]);

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Deactivate' }));
    const dialog = screen.getByRole('dialog', { name: /Deactivate/ });
    expect(api.calls).toHaveLength(from);
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(screen.getByRole('button', { name: 'Deactivate' })).toHaveFocus();
    await user.click(screen.getByRole('button', { name: 'Deactivate' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Deactivate' }));
    await expectCalls(api, from, [
      'PATCH /api/admin/universities/u-1 | Bearer admin-token | {"is_active":false}',
      'GET /api/admin/universities | Bearer admin-token',
    ]);

    const form = screen.getByRole('form', { name: 'Onboard university' });
    await user.type(within(form).getByLabelText('SIS university id'), 'U2');
    from = api.calls.length;
    await user.click(within(form).getByRole('button', { name: 'Onboard and sync' }));
    await expectCalls(api, from, [
      'POST /api/admin/universities | Bearer admin-token | {"sis_university_id":"U2","timezone":"Asia/Beirut"}',
      'GET /api/admin/universities | Bearer admin-token',
    ]);
    expect(within(form).getByLabelText('SIS university id')).toHaveValue('');
  });

  it('shows a refused write and refreshes nothing', async () => {
    const api = mockApi({
      'GET /api/admin/universities': [200, []],
      'POST /api/admin/universities': [
        409,
        { error: { code: 'already_onboarded', message: 'U2 is already onboarded.' } },
      ],
    });
    renderPage('/admin', adminSession);
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Onboard university' });
    // The console's shell also asks who is signed in (its header shows the name).
    await expectCalls(api, 0, [
      'GET /api/admin/universities | Bearer admin-token',
      'GET /api/admin/account | Bearer admin-token',
    ]);
    await user.type(within(form).getByLabelText('SIS university id'), 'U2');
    const from = api.calls.length;
    await user.click(within(form).getByRole('button', { name: 'Onboard and sync' }));
    expect(await screen.findByText('U2 is already onboarded.')).toBeInTheDocument();
    await expectCalls(api, from, [
      'POST /api/admin/universities | Bearer admin-token | {"sis_university_id":"U2","timezone":"Asia/Beirut"}',
    ]);
  });
});

describe('attendance', () => {
  it('finds the session, opens it, and sends every decision about it', async () => {
    const api = mockApi(attendanceRoutes());
    const client = renderPage('/attendance', sisSession);
    const user = userEvent.setup();
    await screen.findByRole('button', { name: 'Take attendance' });
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/attendance/pending-finalization | Bearer sis-token',
      'GET /api/sections | Bearer sis-token',
      'GET /api/adhoc-sessions | Bearer sis-token',
      'GET /api/attendance/current | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["attendance","current"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["attendance","pending"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["sections"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["adhoc-sessions"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);

    let from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Take attendance' }));
    await screen.findByRole('region', { name: 'Taking attendance' });
    await expectCalls(api, from, [
      'POST /api/attendance/sessions | Bearer sis-token | {"session_key":"schedule:c-1:2026-09-21:0800-0930"}',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["attendance","current"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["attendance","pending"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["sections"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["adhoc-sessions"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["attendance","session","sess-1"] | enabled=undefined | refetchInterval=15000 | staleTime=undefined | retry=false',
    ]);

    from = api.calls.length;
    const review = screen.getByRole('region', { name: 'Needs review' });
    await user.click(within(review).getByRole('button', { name: 'Mark present' }));
    await expectCalls(api, from, [
      'POST /api/attendance/sessions/sess-1/suggestions/st-2 | Bearer sis-token | {"decision":"confirm"}',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
    ]);

    const present = screen.getByRole('table', { name: 'Present' });
    from = api.calls.length;
    await user.click(within(present).getByRole('button', { name: 'Confirm' }));
    await expectCalls(api, from, [
      'POST /api/attendance/sessions/sess-1/records/st-1/confirm | Bearer sis-token',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
    ]);

    from = api.calls.length;
    await user.click(within(present).getByRole('button', { name: 'Not present' }));
    await expectCalls(api, from, [
      'PATCH /api/attendance/sessions/sess-1/records/st-1 | Bearer sis-token | {"status":"absent"}',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
    ]);

    const notSeen = screen.getByRole('table', { name: 'Not seen yet' });
    const lina = within(notSeen).getByRole('row', { name: /Lina Aoun/ });
    from = api.calls.length;
    await user.click(within(lina).getByRole('button', { name: 'Mark present' }));
    await expectCalls(api, from, [
      'PATCH /api/attendance/sessions/sess-1/records/st-3 | Bearer sis-token | {"status":"present"}',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
    ]);

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'End session' }));
    await expectCalls(api, from, [
      'POST /api/attendance/sessions/sess-1/end | Bearer sis-token',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
    ]);

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Finalize attendance' }));
    await waitFor(() =>
      expect(screen.queryByRole('region', { name: 'Taking attendance' })).not.toBeInTheDocument(),
    );
    await expectCalls(api, from, [
      'POST /api/attendance/sessions/sess-1/finalize | Bearer sis-token',
      'GET /api/attendance/current | Bearer sis-token',
      'GET /api/attendance/pending-finalization | Bearer sis-token',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
      'GET /api/attendance/current | Bearer sis-token',
      'GET /api/attendance/pending-finalization | Bearer sis-token',
      'GET /api/attendance/sessions/sess-1 | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["attendance","current"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["attendance","pending"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["sections"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["adhoc-sessions"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["attendance","session","sess-1"] | unobserved',
    ]);
  });

  it('creates and removes an extra session and refreshes what depends on it', async () => {
    const api = mockApi(
      attendanceRoutes({
        'GET /api/attendance/current': [200, NO_SESSION],
        'GET /api/adhoc-sessions': [200, [ADHOC]],
        'POST /api/adhoc-sessions': [201, ADHOC],
        'DELETE /api/adhoc-sessions/a-1': [204, null],
      }),
    );
    renderPage('/attendance', sisSession);
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Create extra session' });
    await within(form).findByRole('option', { name: /CSIS222-A/ });
    await screen.findByRole('button', { name: 'Remove' });
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/attendance/pending-finalization | Bearer sis-token',
      'GET /api/sections | Bearer sis-token',
      'GET /api/adhoc-sessions | Bearer sis-token',
      'GET /api/attendance/current | Bearer sis-token',
      'GET /api/dashboard/today | Bearer sis-token',
    ]);

    await user.selectOptions(within(form).getByLabelText('Course and section'), 's-1');
    await user.clear(within(form).getByLabelText('Date'));
    await user.type(within(form).getByLabelText('Date'), '2026-09-26');
    await user.type(within(form).getByLabelText('Start'), '10:00');
    await user.type(within(form).getByLabelText('End'), '11:30');
    let from = api.calls.length;
    await user.click(within(form).getByRole('button', { name: 'Add extra session' }));
    await expectCalls(api, from, [
      'POST /api/adhoc-sessions | Bearer sis-token | {"section_id":"s-1","date":"2026-09-26","start_time":"10:00","end_time":"11:30"}',
      'GET /api/adhoc-sessions | Bearer sis-token',
      'GET /api/dashboard/today | Bearer sis-token',
      'GET /api/attendance/current | Bearer sis-token',
    ]);
    expect(screen.getByRole('status')).toHaveTextContent('Extra session added.');

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Remove' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove session' }));
    await expectCalls(api, from, [
      'DELETE /api/adhoc-sessions/a-1 | Bearer sis-token',
      'GET /api/adhoc-sessions | Bearer sis-token',
      'GET /api/dashboard/today | Bearer sis-token',
      'GET /api/attendance/current | Bearer sis-token',
    ]);
    expect(screen.queryByText('Extra session added.')).not.toBeInTheDocument();
  });

  it('opens a session that is waiting to be finalized', async () => {
    const ended = { ...LIVE, session: { ...LIVE.session, id: 'sess-0', status: 'ended' } };
    const api = mockApi(
      attendanceRoutes({
        'GET /api/attendance/current': [200, NO_SESSION],
        'GET /api/attendance/pending-finalization': [
          200,
          [{ id: 'sess-0', course: COURSE, session_date: '2026-09-20', present_count: 2, roster_count: 3 }],
        ],
        'GET /api/attendance/sessions/sess-0': [200, ended],
      }),
    );
    const client = renderPage('/attendance', sisSession);
    const user = userEvent.setup();
    await screen.findByRole('button', { name: 'Review and finalize' });
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/attendance/pending-finalization | Bearer sis-token',
      'GET /api/sections | Bearer sis-token',
      'GET /api/adhoc-sessions | Bearer sis-token',
      'GET /api/attendance/current | Bearer sis-token',
      'GET /api/dashboard/today | Bearer sis-token',
    ]);

    const from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Review and finalize' }));
    await screen.findByRole('region', { name: 'Taking attendance' });
    await expectCalls(api, from, [
      'GET /api/attendance/sessions/sess-0 | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["attendance","current"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["attendance","pending"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["sections"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["adhoc-sessions"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["dashboard","today"] | enabled=undefined | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["attendance","session","sess-0"] | enabled=undefined | refetchInterval=15000 | staleTime=undefined | retry=false',
    ]);
  });
});

describe('absence automation', () => {
  it('reads and saves a course’s thresholds', async () => {
    const api = mockApi({
      ...signedIn(DIRECTOR_ME),
      'GET /api/sections': [200, SECTIONS],
      'GET /api/courses/c-1/automation-config': [200, CONFIG],
      'PUT /api/courses/c-1/automation-config': [200, { ...CONFIG, warning_threshold: 4, is_default: false }],
    });
    const client = renderPage('/course-settings', sisSession);
    const user = userEvent.setup();
    const course = await screen.findByLabelText('Course');
    await within(course).findByRole('option', { name: /CSIS222/ });
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/sections | Bearer sis-token',
    ]);

    let from = api.calls.length;
    await user.selectOptions(course, 'c-1');
    const warning = await screen.findByLabelText('Warning threshold');
    await expectCalls(api, from, [
      'GET /api/courses/c-1/automation-config | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["sections"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["automation-config","c-1"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);

    await user.clear(warning);
    await user.type(warning, '4');
    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await expectCalls(api, from, [
      'PUT /api/courses/c-1/automation-config | Bearer sis-token | {"warning_threshold":4,"drop_threshold":6,"re_ask_interval":1}',
      'GET /api/courses/c-1/automation-config | Bearer sis-token',
    ]);
  });

  it('answers drop prompts on the dashboard, and reloads them when the SIS refuses', async () => {
    const api = mockApi({
      ...signedIn(INSTRUCTOR_ME),
      'GET /api/dashboard/today': [200, { sessions: [] }],
      'GET /api/drop-prompts': [
        200,
        [prompt('p-1', 'st-1', 'Sara Nassar'), prompt('p-2', 'st-2', 'Omar Haddad')],
      ],
      'POST /api/drop-prompts/p-1/decision': [200, { ...prompt('p-1', 'st-1', 'Sara Nassar'), status: 'answered_no' }],
      'POST /api/drop-prompts/p-2/decision': [
        502,
        { error: { code: 'sis_unavailable', message: 'The SIS did not answer.' } },
      ],
    });
    const client = renderPage('/dashboard', sisSession);
    const user = userEvent.setup();
    await screen.findByRole('button', { name: 'No, keep Sara Nassar' });
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/drop-prompts | Bearer sis-token',
      'GET /api/dashboard/today | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["dashboard","today"] | enabled=undefined | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["drop-prompts"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
    ]);

    let from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'No, keep Sara Nassar' }));
    await expectCalls(api, from, [
      'POST /api/drop-prompts/p-1/decision | Bearer sis-token | {"decision":"no"}',
      'GET /api/drop-prompts | Bearer sis-token',
    ]);

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Yes, drop Omar Haddad' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Yes, Drop Student' }));
    expect(await screen.findByText('The SIS did not answer.')).toBeInTheDocument();
    await expectCalls(api, from, [
      'POST /api/drop-prompts/p-2/decision | Bearer sis-token | {"decision":"yes"}',
      'GET /api/drop-prompts | Bearer sis-token',
    ]);
  });

  it('reads the notifications log and the channel status', async () => {
    const api = mockApi({
      ...signedIn(INSTRUCTOR_ME),
      'GET /api/notifications': [200, []],
      'GET /api/notifications/channels': [200, CHANNELS],
    });
    const client = renderPage('/notifications', sisSession);
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/notifications | Bearer sis-token',
      'GET /api/notifications/channels | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["notifications"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["notification-channels"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);
  });
});

describe('face enrollment', () => {
  const descriptors = {};

  beforeEach(() => {
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: vi.fn() }] })),
      },
    });
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(() => Promise.resolve());
    for (const name of ['videoWidth', 'videoHeight']) {
      descriptors[name] = Object.getOwnPropertyDescriptor(HTMLVideoElement.prototype, name);
      Object.defineProperty(HTMLVideoElement.prototype, name, {
        configurable: true,
        get: () => (name === 'videoWidth' ? 640 : 480),
      });
    }
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(() => ({ drawImage: vi.fn() }));
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((callback) =>
      callback(new Blob([new Uint8Array([4, 5, 6])], { type: 'image/jpeg' })),
    );
  });

  afterEach(() => {
    delete navigator.mediaDevices;
    for (const [name, descriptor] of Object.entries(descriptors)) {
      if (descriptor) Object.defineProperty(HTMLVideoElement.prototype, name, descriptor);
      else delete HTMLVideoElement.prototype[name];
    }
  });

  it('lists students, enrolls, verifies and deletes with the director token', async () => {
    const api = mockApi({
      ...signedIn(DIRECTOR_ME),
      'GET /api/students': [200, STUDENTS],
      'POST /api/students/st-1/face-enrollment': [
        201,
        { student_id: 'st-1', photos_accepted: 3, model_version: 'c'.repeat(64), consistency: 0.94 },
      ],
      'POST /api/students/st-2/face-enrollment/verify': [
        200,
        {
          outcome: 'accept',
          is_expected_student: true,
          best: { name: 'Omar Haddad', similarity: 0.81 },
          runner_up: null,
        },
      ],
      'DELETE /api/students/st-2/face-enrollment': [204, null],
    });
    const client = renderPage('/enrollment', sisSession);
    const user = userEvent.setup();
    const select = await screen.findByLabelText('Student');
    await within(select).findByRole('option', { name: /Sara Nassar/ });
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/students | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["enrollment","students"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);

    await user.selectOptions(select, within(select).getByRole('option', { name: /Sara Nassar/ }));
    await user.upload(screen.getByLabelText('Use existing photos'), [
      jpeg('one.jpg'),
      jpeg('two.jpg'),
      jpeg('three.jpg'),
    ]);
    let from = api.calls.length;
    await user.click(screen.getByRole('button', { name: /Enroll Sara Nassar/ }));
    await screen.findByText(/Enrolled from 3 photos/);
    await expectCalls(api, from, [
      'POST /api/students/st-1/face-enrollment | Bearer sis-token | photos=capture-0.jpg photos=capture-1.jpg photos=capture-2.jpg',
      'GET /api/students | Bearer sis-token',
    ]);

    await user.selectOptions(select, within(select).getByRole('option', { name: /Omar Haddad/ }));
    await user.click(screen.getByRole('button', { name: 'Start camera' }));
    await screen.findByRole('button', { name: 'Stop camera' });
    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Capture and check' }));
    await screen.findByText('Recognised');
    await expectCalls(api, from, [
      'POST /api/students/st-2/face-enrollment/verify | Bearer sis-token | photo=verify.jpg',
    ]);

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Delete enrollment' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete enrollment' }));
    await expectCalls(api, from, [
      'DELETE /api/students/st-2/face-enrollment | Bearer sis-token',
      'GET /api/students | Bearer sis-token',
    ]);
  });
});

describe('proctoring', () => {
  beforeEach(() => {
    pinHeaderReads = true;
  });
  afterEach(() => {
    pinHeaderReads = false;
  });

  it('starts an exam, settles it, reviews a flag, pairs a camera and ends it', async () => {
    const api = mockApi({
      ...signedIn(INSTRUCTOR_ME),
      'GET /api/sections': [200, SECTIONS],
      'GET /api/exams': [200, []],
      'GET /api/exams/awaiting-review': [200, []],
      'POST /api/exams': [201, EXAM],
      'GET /api/exams/exam-1': [200, EXAM],
      'GET /api/exams/exam-1/camera-codes': [200, []],
      'POST /api/exams/exam-1/close-grace': [200, EXAM],
      'PATCH /api/exams/exam-1/events/ev-1': [200, { ...EVENT, review_status: 'confirmed' }],
      'POST /api/exams/exam-1/camera-codes': [
        201,
        { id: 'cc-1', code: 'ABCD2345', label: 'Back of hall', expires_at: '2026-09-21T11:00:00Z' },
      ],
      'POST /api/exams/exam-1/end': [200, EXAM],
    });
    const client = renderPage('/proctoring', sisSession);
    const user = userEvent.setup();
    const section = await screen.findByLabelText(/CSIS222-A/);
    // The header's flag counter asks for the two exam lists first; the page shares those reads.
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/exams | Bearer sis-token',
      'GET /api/exams/awaiting-review | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/proctoring/clip-policy | Bearer sis-token',
      'GET /api/sections | Bearer sis-token',
    ]);
    expectCached(client, [
      '["exams"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams"] | enabled=true | refetchInterval=30000 | staleTime=undefined | retry=false',
      '["exams"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["sections"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["clip-policy"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
    ]);

    await user.click(section);
    let from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Start exam' }));
    await screen.findByRole('region', { name: 'Exam' });
    await expectCalls(api, from, [
      'POST /api/exams | Bearer sis-token | {"duration_minutes":120,"grace_minutes":15,"section_ids":["s-1"]}',
      'GET /api/exams | Bearer sis-token',
      'GET /api/exams/awaiting-review | Bearer sis-token',
      'GET /api/exams/exam-1 | Bearer sis-token',
      'GET /api/exams/exam-1/camera-codes | Bearer sis-token',
    ]);
    expectCached(client, [
      '["exams"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams"] | enabled=true | refetchInterval=30000 | staleTime=undefined | retry=false',
      '["exams"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["sections"] | unobserved',
      '["clip-policy"] | unobserved',
      '["exam","exam-1"] | enabled=undefined | refetchInterval=15000 | staleTime=undefined | retry=false',
      '["camera-codes","exam-1"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Settle the register now' }));
    await expectCalls(api, from, [
      'POST /api/exams/exam-1/close-grace | Bearer sis-token',
      'GET /api/exams/exam-1 | Bearer sis-token',
    ]);

    from = api.calls.length;
    const events = screen.getByRole('table', { name: 'Proctoring events' });
    await user.click(within(events).getByRole('button', { name: 'Confirm' }));
    await expectCalls(api, from, [
      'PATCH /api/exams/exam-1/events/ev-1 | Bearer sis-token | {"review_status":"confirmed"}',
      'GET /api/exams/exam-1 | Bearer sis-token',
      'GET /api/exams/awaiting-review | Bearer sis-token',
    ]);

    await user.type(screen.getByLabelText('Camera label'), 'Back of hall');
    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'Get a pairing code' }));
    await screen.findByText('ABCD2345');
    await expectCalls(api, from, [
      'POST /api/exams/exam-1/camera-codes | Bearer sis-token | {"label":"Back of hall"}',
      'GET /api/exams/exam-1/camera-codes | Bearer sis-token',
    ]);

    from = api.calls.length;
    await user.click(screen.getByRole('button', { name: 'End exam' }));
    await expectCalls(api, from, [
      'POST /api/exams/exam-1/end | Bearer sis-token',
      'GET /api/exams | Bearer sis-token',
      'GET /api/exams/awaiting-review | Bearer sis-token',
      'GET /api/exams/exam-1 | Bearer sis-token',
    ]);
    expectCached(client, [
      '["exams"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams"] | enabled=true | refetchInterval=30000 | staleTime=undefined | retry=false',
      '["exams"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=true | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["sections"] | unobserved',
      '["clip-policy"] | unobserved',
      '["exam","exam-1"] | enabled=undefined | refetchInterval=15000 | staleTime=undefined | retry=false',
      '["camera-codes","exam-1"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);
  });

  it('pairs a room camera without any token', async () => {
    const api = mockApi({
      'POST /api/exams/pair': [
        200,
        { exam_id: 'exam-1', label: 'Back of hall', status: 'pre_attendance', scheduled_end: '2026-09-21T11:00:00Z' },
      ],
    });
    const client = renderPage('/camera');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Pairing code'), 'abcd2345');
    await user.click(screen.getByRole('button', { name: 'Pair' }));
    await screen.findByText('Back of hall');
    await expectCalls(api, 0, [
      'POST /api/exams/pair | no token | {"code":"ABCD2345"}',
    ]);
    expectCached(client, []);
  });
});

describe('reports', () => {
  it('reads the semester summary and the daily digest for the chosen course and day', async () => {
    const today = new Date().toISOString().slice(0, 10);
    const dated = (text) => text.replaceAll(today, 'TODAY');
    const api = mockApi({
      ...signedIn(INSTRUCTOR_ME),
      'GET /api/dashboard/today': [200, { sessions: [] }],
      'GET /api/drop-prompts': [200, []],
      ...REPORT_ROUTES,
    });
    const client = renderPage('/reports', sisSession);
    const user = userEvent.setup();
    await screen.findByRole('group', { name: /^Absences per student/ });
    const date = await screen.findByLabelText('Date');
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/reports/history | Bearer sis-token',
      'GET /api/reports/sections?semester_id=sem-1&course_id=c-1 | Bearer sis-token',
      'GET /api/reports/sessions?semester_id=sem-1&course_id=c-1&page=1&page_size=200&sort=start_time&dir=asc | Bearer sis-token',
      'GET /api/reports/semester?course_id=c-1&semester_id=sem-1 | Bearer sis-token',
      'GET /api/reports/daily?course_id=c-1&date=TODAY | Bearer sis-token',
      'GET /api/reports/overview?semester_id=sem-1&course_id=c-1 | Bearer sis-token',
    ], dated);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["reports-history"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["reports-sections",""] | unobserved',
      '["reports-sections","?semester_id=sem-1&course_id=c-1"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["reports-overview","?semester_id=sem-1&course_id=c-1"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["reports-sessions","?semester_id=sem-1&course_id=c-1&page=1&page_size=200&sort=start_time&dir=asc"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["report-semester","c-1","sem-1"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["report-daily","c-1","TODAY"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
    ], dated);

    const from = api.calls.length;
    await user.clear(date);
    await user.type(date, '2026-09-21');
    await expectCalls(api, from, [
      'GET /api/reports/daily?course_id=c-1&date=2026-09-21 | Bearer sis-token',
    ], dated);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["reports-history"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["reports-sections",""] | unobserved',
      '["reports-sections","?semester_id=sem-1&course_id=c-1"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["reports-overview","?semester_id=sem-1&course_id=c-1"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["reports-sessions","?semester_id=sem-1&course_id=c-1&page=1&page_size=200&sort=start_time&dir=asc"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["report-semester","c-1","sem-1"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["report-daily","c-1","TODAY"] | unobserved',
      '["report-daily","c-1",""] | unobserved',
      '["report-daily","c-1","2026-09-21"] | enabled=true | refetchInterval=undefined | staleTime=undefined | retry=false',
    ], dated);
  });

  it('reads a student’s own record and nothing course-wide', async () => {
    const api = mockApi({
      ...signedIn(STUDENT_ME),
      'GET /api/me/records': [200, MY_RECORDS],
    });
    const client = renderPage('/reports', sisSession);
    await screen.findByRole('table', { name: 'My courses' });
    await expectCalls(api, 0, [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/me/records | Bearer sis-token',
    ]);
    expectCached(client, [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["my-records"] | enabled=undefined | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]);
  });
});

describe('a page a role may not use asks the API for nothing', () => {
  const ME = { student: STUDENT_ME, instructor: INSTRUCTOR_ME };

  it.each([
    ['/attendance', 'student', [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
    ], [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["attendance","current"] | enabled=false | refetchInterval=60000 | staleTime=undefined | retry=false',
    ]],
    ['/proctoring', 'student', [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
    ], [
      '["exams"] | enabled=false | refetchInterval=30000 | staleTime=undefined | retry=false',
      '["exams","awaiting-review"] | enabled=false | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
    ]],
    ['/notifications', 'student', [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
    ], [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["notifications"] | enabled=false | refetchInterval=undefined | staleTime=undefined | retry=false',
      '["notification-channels"] | enabled=false | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]],
    ['/dashboard', 'student', [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
      'GET /api/dashboard/today | Bearer sis-token',
    ], [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["dashboard","today"] | enabled=undefined | refetchInterval=60000 | staleTime=undefined | retry=false',
      '["drop-prompts"] | enabled=false | refetchInterval=60000 | staleTime=undefined | retry=false',
    ]],
    ['/enrollment', 'instructor', [
      'GET /api/me | Bearer sis-token',
      'GET /api/branding | Bearer sis-token',
    ], [
      '["branding"] | enabled=undefined | refetchInterval=undefined | staleTime=300000 | retry=false',
      '["enrollment","students"] | enabled=false | refetchInterval=undefined | staleTime=undefined | retry=false',
    ]],
  ])('%s for a %s', async (path, role, calls, cache) => {
    const api = mockApi({
      ...signedIn(ME[role]),
      'GET /api/dashboard/today': [200, { sessions: [] }],
    });
    const client = renderPage(path, sisSession);
    await screen.findByRole('heading', { level: 1 });
    await expectCalls(api, 0, calls);
    expectCached(client, cache);
  });
});
