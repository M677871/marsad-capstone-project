import { screen, within } from '@testing-library/react';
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

const EXAM_ID = 'exam-1';

const SECTIONS = [
  {
    id: 's-1',
    section_name: 'A',
    room: 'B201',
    course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
    semester: { id: 'sem-1', name: 'Fall 2026' },
  },
];

function examState(overrides = {}, examOverrides = {}) {
  return {
    exam: {
      id: EXAM_ID,
      status: 'pre_attendance',
      courses: [{ id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' }],
      sections: [{ id: 's-1', section_name: 'A', room: 'B201' }],
      start_time: '2026-09-21T09:00:00Z',
      scheduled_end: '2026-09-21T11:00:00Z',
      grace_minutes: 15,
      grace_closes_at: '2026-09-21T09:15:00Z',
      pre_attendance_closed_at: null,
      ended_at: null,
      roster_count: 3,
      present_count: 1,
      absent_count: 0,
      pending_count: 2,
      accepting_frames: true,
      ...examOverrides,
    },
    students: [
      {
        student_id: 'st-1',
        name: 'Sara Nassar',
        student_number: 'S001',
        course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
        section_id: 's-1',
        status: 'pending',
        first_detected_at: '2026-09-21T09:02:00Z',
        confidence: 0.91,
        notified_at: null,
      },
      {
        student_id: 'st-2',
        name: 'Omar Haddad',
        student_number: 'S002',
        course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
        section_id: 's-1',
        status: 'pending',
        first_detected_at: null,
        confidence: null,
        notified_at: null,
      },
    ],
    events: [],
    cameras: [],
    frames_processed: 0,
    ...overrides,
  };
}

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

const base = (extra = {}) => ({
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/sections': [200, SECTIONS],
  'GET /api/exams': [200, []],
  'GET /api/exams/awaiting-review': [200, []],
  [`GET /api/exams/${EXAM_ID}`]: [200, examState()],
  [`GET /api/exams/${EXAM_ID}/camera-codes`]: [200, []],
  ...extra,
});

describe('starting an exam', () => {
  it('tells a student that exam attendance is automatic', async () => {
    mockApi(base({ 'GET /api/me': [200, STUDENT_ME] }));
    renderApp('/proctoring', { session: sisSession });
    expect(
      await screen.findByText(/Exam attendance is taken automatically by the room cameras/),
    ).toBeInTheDocument();
  });

  it('lets an instructor choose several sections for one hall', async () => {
    const { calls } = mockApi(
      base({ 'POST /api/exams': [201, examState()] }),
    );
    renderApp('/proctoring', { session: sisSession });
    const user = userEvent.setup();

    await user.click(await screen.findByLabelText(/CSIS222-A/));
    await user.click(screen.getByRole('button', { name: 'Start exam' }));

    const post = calls.find((call) => call.method === 'POST');
    expect(post.body.section_ids).toEqual(['s-1']);
    expect(post.body.grace_minutes).toBe(15);
  });

  it('cannot start with no sections chosen', async () => {
    mockApi(base());
    renderApp('/proctoring', { session: sisSession });
    expect(await screen.findByRole('button', { name: 'Start exam' })).toBeDisabled();
  });

  it('explains the grace window before it is started', async () => {
    mockApi(base());
    renderApp('/proctoring', { session: sisSession });
    expect(
      await screen.findByText(/Latecomers are still recognised during the grace window/),
    ).toBeInTheDocument();
  });

  it('names the students when two sections clash', async () => {
    mockApi(
      base({
        'POST /api/exams': [
          422,
          {
            error: {
              code: 'student_in_two_sections',
              message: 'These students are enrolled in more than one section of this exam',
              details: { students: ['Sara Nassar'] },
            },
          },
        ],
      }),
    );
    renderApp('/proctoring', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText(/CSIS222-A/));
    await user.click(screen.getByRole('button', { name: 'Start exam' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('more than one section');
    expect(screen.getByText('Sara Nassar')).toBeInTheDocument();
  });
});

describe('during the grace window', () => {
  async function openExam(routes) {
    const api = mockApi(routes);
    renderApp('/proctoring', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Open' }));
    await screen.findByRole('region', { name: 'Exam' });
    return { api, user };
  }

  const running = (extra = {}) =>
    base({
      'GET /api/exams': [200, [examState().exam]],
      ...extra,
    });

  it('shows who has arrived without calling anyone absent yet', async () => {
    await openExam(running());
    const register = screen.getByRole('table', { name: 'Exam register' });
    expect(within(register).getByText('seen 12:02:00 PM')).toBeDefined;
    expect(register).toHaveTextContent('not yet seen');
    expect(register).not.toHaveTextContent('absent');
    expect(
      screen.getByText(/Nobody is absent yet/),
    ).toBeInTheDocument();
  });

  it('offers to settle the register early', async () => {
    const { api, user } = await openExam(
      running({ 'POST /api/exams/exam-1/close-grace': [200, examState({}, { status: 'monitoring' })] }),
    );
    await user.click(screen.getByRole('button', { name: 'Settle the register now' }));
    expect(api.calls.some((call) => call.path.endsWith('/close-grace'))).toBe(true);
  });

  it('says that only a clip around each flag is kept, and that nothing is a judgement', async () => {
    await openExam(running());
    const statement = screen.getByText(/Frames are analysed and discarded/);
    expect(statement).toHaveTextContent(/except a short clip around each flag/);
    expect(statement).toHaveTextContent(/deleted on a schedule/);
    expect(statement).toHaveTextContent(/Nothing here is a judgement/);
  });
});

describe('reviewing proctoring events', () => {
  async function openMonitoring(extra = {}) {
    const state = examState({ events: [EVENT] }, { status: 'monitoring', absent_count: 1, present_count: 1 });
    const api = mockApi(
      base({
        'GET /api/exams': [200, [state.exam]],
        [`GET /api/exams/${EXAM_ID}`]: [200, state],
        ...extra,
      }),
    );
    renderApp('/proctoring', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Open' }));
    await screen.findByRole('region', { name: 'Exam' });
    return { api, user };
  }

  it('presents an event as something to look at, not a verdict', async () => {
    await openMonitoring();
    expect(screen.getByText('Flagged for review (1)')).toBeInTheDocument();
    const table = screen.getByRole('table', { name: 'Proctoring events' });
    expect(table).toHaveTextContent('Sara Nassar');
    expect(table).toHaveTextContent('Phone');
    expect(within(table).getByRole('button', { name: 'Confirm' })).toBeInTheDocument();
    expect(within(table).getByRole('button', { name: 'Dismiss' })).toBeInTheDocument();
    expect(table).not.toHaveTextContent(/cheat|violation|caught/i);
  });

  it('raises a new flag as an alert that stays until it is acknowledged', async () => {
    const { user } = await openMonitoring();
    const alert = screen.getByText(/Phone detected/).closest('.alert-card');
    expect(alert).toHaveTextContent('Sara Nassar');
    expect(alert).toHaveTextContent('confidence 0.82');
    expect(alert).toHaveTextContent('flagged for review');
    expect(alert).not.toHaveTextContent(/cheat|violation|caught/i);
    expect(within(alert).getByRole('link', { name: 'Review' })).toHaveAttribute('href', '#flag-ev-1');

    await user.click(within(alert).getByRole('button', { name: 'Acknowledge' }));
    expect(screen.queryByText(/Phone detected/)).not.toBeInTheDocument();
    // Acknowledging hides the card only: the flag is still waiting, and so is its student's row.
    expect(screen.getByText('Flagged for review (1)')).toBeInTheDocument();
    const register = screen.getByRole('table', { name: 'Exam register' });
    const row = within(register).getByText('Sara Nassar').closest('tr');
    expect(row).toHaveClass('row-flagged');
    expect(row).toHaveTextContent('Flagged for review');
  });

  it('counts the flags waiting for review on the page and on the Proctoring nav item', async () => {
    await openMonitoring();
    expect(await screen.findByText('1 flag to review')).toBeInTheDocument();
    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect(within(nav).getByRole('link', { name: /Proctoring.*1 flag to review/ })).toBeInTheDocument();
  });

  it('sends a confirmation to the API', async () => {
    const { api, user } = await openMonitoring({
      'PATCH /api/exams/exam-1/events/ev-1': [200, { ...EVENT, review_status: 'confirmed' }],
    });
    await user.click(screen.getByRole('button', { name: 'Confirm' }));
    const patch = api.calls.find((call) => call.method === 'PATCH');
    expect(patch.body).toEqual({ review_status: 'confirmed' });
  });

  it('sends a dismissal to the API', async () => {
    const { api, user } = await openMonitoring({
      'PATCH /api/exams/exam-1/events/ev-1': [200, { ...EVENT, review_status: 'dismissed' }],
    });
    await user.click(screen.getByRole('button', { name: 'Dismiss' }));
    const patch = api.calls.find((call) => call.method === 'PATCH');
    expect(patch.body).toEqual({ review_status: 'dismissed' });
  });

  it('shows a reviewed event as settled rather than actionable', async () => {
    const state = examState(
      { events: [{ ...EVENT, review_status: 'confirmed', reviewed_by: 'USR-I1' }] },
      { status: 'monitoring' },
    );
    mockApi(
      base({
        'GET /api/exams': [200, [state.exam]],
        [`GET /api/exams/${EXAM_ID}`]: [200, state],
      }),
    );
    renderApp('/proctoring', { session: sisSession });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Open' }));

    const table = await screen.findByRole('table', { name: 'Proctoring events' });
    expect(table).toHaveTextContent('confirmed');
    expect(within(table).queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument();
  });

  it('shows an unattributed detection rather than hiding it', async () => {
    const state = examState(
      { events: [{ ...EVENT, student_id: null, student_name: null }] },
      { status: 'monitoring' },
    );
    mockApi(
      base({
        'GET /api/exams': [200, [state.exam]],
        [`GET /api/exams/${EXAM_ID}`]: [200, state],
      }),
    );
    renderApp('/proctoring', { session: sisSession });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Open' }));

    const table = await screen.findByRole('table', { name: 'Proctoring events' });
    expect(table).toHaveTextContent('not identified');
  });
});

describe('after the exam has ended', () => {
  const ended = examState(
    { events: [EVENT] },
    { status: 'ended', ended_at: '2026-09-21T11:00:00Z', accepting_frames: false },
  );

  it('keeps an ended exam reachable while it still has flags to review', async () => {
    const { calls } = mockApi(
      base({
        'GET /api/exams/awaiting-review': [200, [{ ...ended.exam, unreviewed_count: 1 }]],
        [`GET /api/exams/${EXAM_ID}`]: [200, ended],
        'PATCH /api/exams/exam-1/events/ev-1': [200, { ...EVENT, review_status: 'dismissed' }],
      }),
    );
    renderApp('/proctoring', { session: sisSession });
    const user = userEvent.setup();

    const list = await screen.findByRole('region', { name: 'Ended exams to review' });
    expect(list).toHaveTextContent('1 to review');
    await user.click(within(list).getByRole('button', { name: 'Review flags' }));

    await screen.findByRole('region', { name: 'Exam' });
    expect(screen.queryByRole('button', { name: 'Start camera' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Dismiss' }));
    const patch = calls.find((call) => call.method === 'PATCH');
    expect(patch.body).toEqual({ review_status: 'dismissed' });
  });

  it('lists nothing once every flag is reviewed', async () => {
    mockApi(base());
    renderApp('/proctoring', { session: sisSession });
    await screen.findByRole('button', { name: 'Start exam' });
    expect(screen.queryByRole('region', { name: 'Ended exams to review' })).not.toBeInTheDocument();
  });
});

describe('pairing an extra room camera', () => {
  it('shows the code once and says so', async () => {
    const state = examState();
    const api = mockApi(
      base({
        'GET /api/exams': [200, [state.exam]],
        'POST /api/exams/exam-1/camera-codes': [
          201,
          { code: 'ABCD2345', label: 'Back of hall', expires_at: '2026-09-21T12:00:00Z' },
        ],
      }),
    );
    renderApp('/proctoring', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Open' }));

    await user.type(await screen.findByLabelText('Camera label'), 'Back of hall');
    await user.click(screen.getByRole('button', { name: 'Get a pairing code' }));

    const status = await screen.findByRole('status');
    expect(status).toHaveTextContent('ABCD2345');
    expect(status).toHaveTextContent('only time the code is shown');
    const post = api.calls.find(
      (c) => c.method === 'POST' && c.path.endsWith('/camera-codes'),
    );
    expect(post.body).toEqual({ label: 'Back of hall' });
  });
});

describe('the paired camera page', () => {
  it('asks for a code and shows nothing about the room until paired', async () => {
    mockApi({});
    renderApp('/camera');
    expect(await screen.findByLabelText('Pairing code')).toBeInTheDocument();
    expect(screen.getByText(/cannot see the roster or the results/)).toBeInTheDocument();
  });

  it('streams once paired, and still shows no names', async () => {
    const { calls } = mockApi({
      'POST /api/exams/pair': [
        200,
        {
          exam_id: EXAM_ID,
          label: 'Back of hall',
          status: 'pre_attendance',
          scheduled_end: '2026-09-21T11:00:00Z',
        },
      ],
    });
    renderApp('/camera');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Pairing code'), 'abcd2345');
    await user.click(screen.getByRole('button', { name: 'Pair' }));

    expect(await screen.findByText('Back of hall')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Start streaming' })).toBeInTheDocument();
    expect(calls.find((c) => c.method === 'POST').body).toEqual({ code: 'ABCD2345' });
    expect(screen.queryByText('Sara Nassar')).not.toBeInTheDocument();
  });

  it('reports a bad code plainly', async () => {
    mockApi({
      'POST /api/exams/pair': [
        401,
        { error: { code: 'invalid_camera_code', message: 'That pairing code is not valid' } },
      ],
    });
    renderApp('/camera');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Pairing code'), 'WRONG123');
    await user.click(screen.getByRole('button', { name: 'Pair' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('not valid');
  });
});
