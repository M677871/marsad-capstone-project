import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { BRANDING, INSTRUCTOR_ME, SESSION, mockApi, renderApp, sisSession } from '../../../test/utils.jsx';

const SESSION_ID = 'sess-1';

const student = (id, name, number) => ({
  student_id: id,
  name,
  student_number: number,
  section_id: 's-1',
});

const record = (id, name, overrides = {}) => ({
  student_id: id,
  name,
  student_number: 'S00' + id.at(-1),
  section_id: 's-1',
  status: 'present',
  confidence: 0.91,
  marked_by: 'ai',
  review_status: 'unreviewed',
  timestamp: '2026-09-21T05:31:00Z',
  ...overrides,
});

function liveState(overrides = {}) {
  return {
    session: {
      id: SESSION_ID,
      status: 'active',
      source: 'schedule',
      course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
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
      student('st-1', 'Sara Nassar', 'S001'),
      student('st-2', 'Omar Haddad', 'S002'),
      student('st-3', 'Lina Aoun', 'S003'),
    ],
    records: [record('st-1', 'Sara Nassar')],
    suggestions: [],
    not_yet_seen: [student('st-2', 'Omar Haddad', 'S002'), student('st-3', 'Lina Aoun', 'S003')],
    cameras: 0,
    frames_processed: 0,
    ...overrides,
  };
}

const base = (state = liveState(), extra = {}) => ({
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/attendance/current': [200, { now: '2026-09-21T05:30:00Z', session: SESSION, other_matches: 0 }],
  'GET /api/sections': [200, []],
  'GET /api/adhoc-sessions': [200, []],
  'GET /api/attendance/pending-finalization': [200, []],
  'POST /api/attendance/sessions': [201, state],
  [`GET /api/attendance/sessions/${SESSION_ID}`]: [200, state],
  ...extra,
});

async function openLive(user, routes) {
  const api = mockApi(routes);
  renderApp('/attendance', { session: sisSession });
  await user.click(await screen.findByRole('button', { name: 'Take attendance' }));
  await screen.findByRole('region', { name: 'Taking attendance' });
  return api;
}

describe('taking attendance', () => {
  it('opens the session the system detected, without asking which course', async () => {
    const user = userEvent.setup();
    const { calls } = await openLive(user, base());

    const post = calls.find((call) => call.path === '/api/attendance/sessions');
    expect(post.body).toEqual({ session_key: SESSION.key });
    expect(screen.getByText(/1 of 3 seen so far/)).toBeInTheDocument();
  });

  it('separates what the camera saw from what is final', async () => {
    const user = userEvent.setup();
    await openLive(user, base());

    // An AI mark is labelled as such and offered for confirmation.
    expect(screen.getByText('AI · unreviewed')).toBeInTheDocument();
    // The people not seen are NOT called absent.
    const notSeen = screen.getByText(/Not seen yet \(2\)/);
    expect(notSeen).toBeInTheDocument();
    expect(
      screen.getByText(/These become absences only when you finalize the session\./),
    ).toBeInTheDocument();
    expect(screen.queryByText(/^absent$/i)).not.toBeInTheDocument();
  });

  it('says what finalizing will do before you do it', async () => {
    const user = userEvent.setup();
    await openLive(user, base());
    expect(screen.getByText(/Finalizing records 2 absences and closes the session/)).toBeInTheDocument();
  });

  it('offers borderline matches as a decision, not a mark', async () => {
    const user = userEvent.setup();
    await openLive(
      user,
      base(
        liveState({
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
        }),
      ),
    );

    const review = screen.getByRole('region', { name: 'Needs review' });
    expect(review).toHaveTextContent('Omar Haddad');
    expect(review).toHaveTextContent('0.42');
    expect(
      screen.getByText(/Nothing is recorded until you decide\./),
    ).toBeInTheDocument();
    expect(within(review).getByRole('button', { name: 'Mark present' })).toBeInTheDocument();
    expect(within(review).getByRole('button', { name: 'Dismiss' })).toBeInTheDocument();
  });

  it('sends a suggestion decision to the API', async () => {
    const user = userEvent.setup();
    const { calls } = await openLive(
      user,
      base(
        liveState({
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
        }),
        {
          'POST /api/attendance/sessions/sess-1/suggestions/st-2': [200, liveState()],
        },
      ),
    );

    const review = screen.getByRole('region', { name: 'Needs review' });
    await user.click(within(review).getByRole('button', { name: 'Mark present' }));
    const decision = calls.find((call) => call.path.includes('/suggestions/'));
    expect(decision.body).toEqual({ decision: 'confirm' });
  });

  it('lets the instructor mark someone the camera missed', async () => {
    const user = userEvent.setup();
    const { calls } = await openLive(
      user,
      base(liveState(), {
        'PATCH /api/attendance/sessions/sess-1/records/st-2': [200, record('st-2', 'Omar Haddad')],
      }),
    );

    const row = screen.getByText('Omar Haddad').closest('tr');
    await user.click(within(row).getByRole('button', { name: 'Mark present' }));
    const patch = calls.find((call) => call.method === 'PATCH');
    expect(patch.path).toBe('/api/attendance/sessions/sess-1/records/st-2');
    expect(patch.body).toEqual({ status: 'present' });
  });

  it('lets the instructor take back a mark the camera made', async () => {
    const user = userEvent.setup();
    const { calls } = await openLive(
      user,
      base(liveState(), {
        'PATCH /api/attendance/sessions/sess-1/records/st-1': [
          200,
          record('st-1', 'Sara Nassar', { status: 'absent', marked_by: 'instructor:USR-I1' }),
        ],
      }),
    );

    const row = screen.getByText('Sara Nassar').closest('tr');
    await user.click(within(row).getByRole('button', { name: 'Not present' }));
    const patch = calls.find((call) => call.method === 'PATCH');
    expect(patch.body).toEqual({ status: 'absent' });
  });

  it('confirms an AI mark without claiming a human saw it', async () => {
    const user = userEvent.setup();
    const { calls } = await openLive(
      user,
      base(liveState(), {
        'POST /api/attendance/sessions/sess-1/records/st-1/confirm': [
          200,
          record('st-1', 'Sara Nassar', { review_status: 'confirmed' }),
        ],
      }),
    );

    const row = screen.getByText('Sara Nassar').closest('tr');
    await user.click(within(row).getByRole('button', { name: 'Confirm' }));
    expect(calls.some((call) => call.path.endsWith('/confirm'))).toBe(true);
  });

  it('shows a mark the instructor made as theirs, with no model confidence', async () => {
    const user = userEvent.setup();
    await openLive(
      user,
      base(
        liveState({
          records: [
            record('st-1', 'Sara Nassar', {
              marked_by: 'instructor:USR-I1',
              review_status: 'overridden',
              confidence: null,
            }),
          ],
        }),
      ),
    );

    const row = screen.getByText('Sara Nassar').closest('tr');
    expect(within(row).getByText('you')).toBeInTheDocument();
    expect(row).toHaveTextContent('—'); // no confidence for a human decision
    expect(within(row).queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument();
  });

  it('finalizes and closes the session', async () => {
    const user = userEvent.setup();
    const { calls } = await openLive(
      user,
      base(liveState(), {
        'POST /api/attendance/sessions/sess-1/finalize': [
          200,
          { session_id: SESSION_ID, present: 1, absent: 2, finalized_at: '2026-09-21T06:31:00Z' },
        ],
      }),
    );

    await user.click(screen.getByRole('button', { name: 'Finalize attendance' }));
    expect(calls.some((call) => call.path.endsWith('/finalize'))).toBe(true);
  });

  it('says that frames are not stored', async () => {
    const user = userEvent.setup();
    await openLive(user, base());
    expect(
      screen.getByText(/Frames are analysed and discarded\. No video or image is stored/),
    ).toBeInTheDocument();
  });

  it('an ended session is shown as not finalized rather than as done', async () => {
    const user = userEvent.setup();
    const ended = liveState();
    ended.session.status = 'ended';
    ended.session.accepting_frames = false;
    await openLive(user, base(ended));

    expect(screen.getByText('Ended — not finalized')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Start camera' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Finalize attendance' })).toBeInTheDocument();
  });
});

describe('sessions waiting to be finalized', () => {
  it('lists them, because they have left the dashboard', async () => {
    mockApi(
      base(liveState(), {
        'GET /api/attendance/pending-finalization': [
          200,
          [
            {
              id: 'sess-old',
              course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
              sections: [{ id: 's-1', section_name: 'A', room: 'B201' }],
              session_date: '2026-09-20',
              start_time: '2026-09-20T05:00:00Z',
              end_time: '2026-09-20T06:30:00Z',
              ended_at: '2026-09-20T06:30:00Z',
              present_count: 5,
              roster_count: 8,
            },
          ],
        ],
      }),
    );
    renderApp('/attendance', { session: sisSession });

    const waiting = await screen.findByRole('region', { name: 'Waiting to be finalized' });
    expect(waiting).toHaveTextContent('CSIS222');
    expect(waiting).toHaveTextContent('5 of 8 seen');
    expect(
      screen.getByText(/Their absences are not recorded until you review and finalize them\./),
    ).toBeInTheDocument();
  });
});
