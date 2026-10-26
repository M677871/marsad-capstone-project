import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { BRANDING, INSTRUCTOR_ME, SESSION, mockApi, renderApp, sisSession } from '../../../test/utils.jsx';

// A face too close to two confirmed twins to tell apart arrives as a suggestion that names both
// (TWIN_REVIEW_MARGIN); the instructor decides. An ordinary suggestion shows no twin.

const SESSION_ID = 'sess-1';

const suggestion = (overrides = {}) => ({
  student_id: 'st-2',
  name: 'Omar Haddad',
  similarity: 0.91,
  sightings: 3,
  first_seen: '2026-09-21T05:31:00Z',
  last_seen: '2026-09-21T05:32:00Z',
  ...overrides,
});

function liveState(suggestions) {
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
      present_count: 0,
      roster_count: 2,
      accepting_frames: true,
    },
    roster: [
      { student_id: 'st-2', name: 'Omar Haddad', student_number: 'S002', section_id: 's-1' },
      { student_id: 'st-3', name: 'Ziad Haddad', student_number: 'S003', section_id: 's-1' },
    ],
    records: [],
    suggestions,
    not_yet_seen: [],
    cameras: 0,
    frames_processed: 0,
  };
}

async function openLive(state) {
  mockApi({
    'GET /api/me': [200, INSTRUCTOR_ME],
    'GET /api/branding': [200, BRANDING],
    'GET /api/attendance/current': [200, { now: '2026-09-21T05:30:00Z', session: SESSION, other_matches: 0 }],
    'GET /api/sections': [200, []],
    'GET /api/adhoc-sessions': [200, []],
    'GET /api/attendance/pending-finalization': [200, []],
    'POST /api/attendance/sessions': [201, state],
    [`GET /api/attendance/sessions/${SESSION_ID}`]: [200, state],
  });
  const user = userEvent.setup();
  renderApp('/attendance', { session: sisSession });
  await user.click(await screen.findByRole('button', { name: 'Take attendance' }));
  return screen.findByRole('region', { name: 'Needs review' });
}

describe('a confirmed twin in the review list', () => {
  it('names both twins and says what to do', async () => {
    const review = await openLive(
      liveState([suggestion({ twin: { student_id: 'st-3', name: 'Ziad Haddad', similarity: 0.86 } })]),
    );
    expect(review).toHaveTextContent('Omar Haddad');
    expect(review).toHaveTextContent('or Ziad Haddad (0.86), their confirmed twin');
    expect(review).toHaveTextContent('If it is Ziad Haddad, dismiss this and mark them in the roster.');
  });

  it('shows nothing extra for an ordinary suggestion', async () => {
    const review = await openLive(liveState([suggestion({ similarity: 0.42 })]));
    expect(review).toHaveTextContent('Omar Haddad');
    expect(review).not.toHaveTextContent('twin');
  });
});
