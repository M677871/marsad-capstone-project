import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { BRANDING, INSTRUCTOR_ME, mockApi, renderApp, sisSession } from '../../../test/utils.jsx';

// Evidence clips and "Flag incident" on the live Proctoring page.

const EXAM_ID = 'exam-1';

const EXAM = {
  id: EXAM_ID,
  status: 'monitoring',
  courses: [{ id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' }],
  sections: [{ id: 's-1', section_name: 'A', room: 'B201' }],
  start_time: '2026-09-21T09:00:00Z',
  scheduled_end: '2026-09-21T11:00:00Z',
  grace_minutes: 15,
  grace_closes_at: '2026-09-21T09:15:00Z',
  pre_attendance_closed_at: '2026-09-21T09:15:00Z',
  ended_at: null,
  roster_count: 1,
  present_count: 1,
  absent_count: 0,
  pending_count: 0,
  accepting_frames: true,
};

const SARA = {
  student_id: 'st-1',
  name: 'Sara Nassar',
  student_number: 'S001',
  course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
  section_id: 's-1',
  status: 'present',
  first_detected_at: '2026-09-21T09:02:00Z',
  confidence: 0.91,
  notified_at: null,
};

const CLIP = {
  id: 'clip-1',
  status: 'ready',
  can_watch: true,
  scope: 'zone',
  started_at: '2026-09-21T09:29:55Z',
  ended_at: '2026-09-21T09:30:05Z',
  duration_seconds: 10,
  marker_seconds: 5,
  purge_after: '2026-12-20T09:30:00Z',
  purged_at: null,
  failure_reason: null,
  note: null,
};

const flag = (overrides = {}) => ({
  id: 'ev-1',
  student_id: 'st-1',
  student_name: 'Sara Nassar',
  camera_id: 'user:USR-I1',
  event_type: 'phone_detected',
  confidence: 0.82,
  timestamp: '2026-09-21T09:30:00Z',
  ended_at: '2026-09-21T09:30:00Z',
  review_status: 'unreviewed',
  reviewed_by: null,
  reviewed_at: null,
  details: {},
  flagged_by: null,
  clip: CLIP,
  ...overrides,
});

const live = (events, extra = {}) => ({
  exam: EXAM,
  students: [SARA],
  events,
  cameras: [],
  frames_processed: 0,
  camera_feeds: [],
  seated_student_ids: [],
  ...extra,
});

const POLICY = {
  enabled: true,
  encoder_available: true,
  scope: 'zone',
  pre_roll_seconds: 5,
  post_roll_seconds: 5,
  max_seconds: 45,
  retention_dismissed_days: 7,
  retention_kept_days: 90,
};

function routes(state, extra = {}) {
  return {
    'GET /api/me': [200, INSTRUCTOR_ME],
    'GET /api/branding': [200, BRANDING],
    'GET /api/sections': [200, []],
    'GET /api/exams': [200, [EXAM]],
    'GET /api/exams/awaiting-review': [200, []],
    'GET /api/proctoring/clip-policy': [200, POLICY],
    [`GET /api/exams/${EXAM_ID}`]: [200, state],
    [`GET /api/exams/${EXAM_ID}/camera-codes`]: [200, []],
    ...extra,
  };
}

async function openExam(state, extra) {
  const api = mockApi(routes(state, extra));
  renderApp('/proctoring', { session: sisSession });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Open' }));
  await screen.findByRole('region', { name: 'Exam' });
  return { api, user };
}

/** Serve the clip stream (binary, ranged) on top of mockApi's JSON routes. */
function serveClip(bytes = new Uint8Array([0, 0, 0, 24, 102, 116, 121, 112])) {
  const previous = globalThis.fetch.getMockImplementation();
  const requests = [];
  globalThis.fetch.mockImplementation(async (input, init = {}) => {
    if (new URL(input).pathname.endsWith('/clip/stream')) {
      requests.push({ url: String(input), headers: init.headers ?? {} });
      return new Response(bytes, {
        status: 206,
        headers: { 'Content-Type': 'video/mp4', 'Content-Range': `bytes 0-${bytes.length - 1}/${bytes.length}` },
      });
    }
    return previous(input, init);
  });
  return requests;
}

describe('a flag’s clip on the live page', () => {
  it('says what state each clip is in', async () => {
    await openExam(
      live([
        flag({ id: 'a', clip: { ...CLIP, status: 'processing' } }),
        flag({ id: 'b', clip: { ...CLIP, status: 'failed', failure_reason: 'ffmpeg failed' } }),
        flag({ id: 'c', clip: { ...CLIP, status: 'expired', purged_at: '2026-12-20T09:30:00Z' } }),
        flag({ id: 'd', clip: { ...CLIP, can_watch: false } }),
        flag({ id: 'e', clip: null }),
      ]),
    );
    const table = screen.getByRole('table', { name: 'Proctoring events' });
    expect(table).toHaveTextContent('Clip processing');
    expect(table).toHaveTextContent('The clip could not be made: ffmpeg failed');
    expect(table).toHaveTextContent(/The clip was deleted on/);
    expect(table).toHaveTextContent("Only this student's own instructor and the university's directors");
    expect(table).toHaveTextContent('No clip was recorded for this flag.');
    expect(table).not.toHaveTextContent(/cheat|violation|caught/i);
  });

  it('plays a ready clip inline, marks the moment, and puts the decision beside it', async () => {
    const { api, user } = await openExam(live([flag()]), {
      'PATCH /api/exams/exam-1/events/ev-1': [200, flag({ review_status: 'confirmed' })],
    });
    const requests = serveClip();

    await user.click(screen.getByRole('button', { name: 'Watch clip (0:10)' }));
    const panel = await screen.findByRole('group', { name: /Clip of the flag at/ });
    const video = await within(panel).findByLabelText('Clip of the flagged moment');
    expect(video.tagName).toBe('VIDEO');
    expect(video).toHaveAttribute('src', 'blob:mock');
    expect(within(panel).getByRole('button', { name: 'Jump to the flagged moment (0:05)' })).toBeInTheDocument();
    expect(panel).toHaveTextContent(/The student's seat, cropped\. Kept until .*2026\. Shown only inside Mrsad\./);

    // The token travels in a header; the URL carries nothing that would let it be replayed.
    expect(requests).toHaveLength(1);
    expect(requests[0].headers.Authorization).toMatch(/^Bearer /);
    expect(requests[0].headers.Range).toBe('bytes=0-2097151');
    expect(requests[0].url).toMatch(/\/api\/exams\/exam-1\/events\/ev-1\/clip\/stream$/);

    // One decision per flag, and it is now beside the video.
    expect(screen.getAllByRole('button', { name: 'Confirm' })).toHaveLength(1);
    await user.click(within(panel).getByRole('button', { name: 'Confirm' }));
    const patch = api.calls.find((call) => call.method === 'PATCH');
    expect(patch.body).toEqual({ review_status: 'confirmed' });
  });

  it('shows an instructor’s own flag for what it is, with no model confidence', async () => {
    await openExam(
      live([flag({ event_type: 'instructor_flag', confidence: null, flagged_by: 'USR-I1' })]),
    );
    const row = screen.getByRole('table', { name: 'Proctoring events' }).querySelector('tbody tr');
    expect(row).toHaveTextContent('Flagged by an instructor');
    expect(row).toHaveTextContent('—');
  });
});

describe('Flag incident', () => {
  const flaggable = live([], {
    camera_feeds: [{ camera_id: 'user:USR-I1', label: 'Exam page camera' }],
    seated_student_ids: ['st-1'],
  });

  it('flags a whole camera', async () => {
    const { api, user } = await openExam(flaggable, {
      'POST /api/exams/exam-1/flags': [201, flag({ event_type: 'instructor_flag', confidence: null })],
    });
    await user.click(screen.getByRole('button', { name: 'Flag incident — Exam page camera' }));
    const post = api.calls.find((call) => call.method === 'POST' && call.path.endsWith('/flags'));
    expect(post.body).toEqual({ camera_id: 'user:USR-I1' });
    expect(await screen.findByRole('status')).toHaveTextContent(/Flagged Exam page camera\./);
  });

  it('flags a seated student’s seat', async () => {
    const { api, user } = await openExam(flaggable, {
      'POST /api/exams/exam-1/flags': [201, flag({ event_type: 'instructor_flag', confidence: null })],
    });
    const register = screen.getByRole('table', { name: 'Exam register' });
    await user.click(within(register).getByRole('button', { name: 'Flag incident: Sara Nassar' }));
    const post = api.calls.find((call) => call.method === 'POST' && call.path.endsWith('/flags'));
    expect(post.body).toEqual({ student_id: 'st-1' });
  });

  it('offers nothing to flag when no camera is streaming', async () => {
    await openExam(live([]));
    expect(screen.queryByRole('button', { name: /^Flag incident/ })).not.toBeInTheDocument();
  });

  it('says why a flag was refused', async () => {
    const { user } = await openExam(flaggable, {
      'POST /api/exams/exam-1/flags': [
        409,
        { error: { code: 'camera_not_streaming', message: 'That camera is not streaming, so there is no recent picture to clip.' } },
      ],
    });
    await user.click(screen.getByRole('button', { name: 'Flag incident — Exam page camera' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That camera is not streaming');
  });
});

describe('the exam start screen', () => {
  it('says the exam is recorded for integrity review, with the server’s own numbers', async () => {
    mockApi(routes(live([]), { 'GET /api/exams': [200, []] }));
    renderApp('/proctoring', { session: sisSession });
    const notice = await screen.findByRole('complementary', { name: 'Recording notice' });
    expect(notice).toHaveTextContent('recorded for integrity review');
    await within(notice).findByText(/about 5 s before to 5 s after, at most 45 s/);
    expect(notice).toHaveTextContent(/deleted 7 days after the dismissal/);
    expect(notice).toHaveTextContent(/90 days after the flag is confirmed/);
    expect(notice).not.toHaveTextContent(/complian|GDPR|lawful/i);
  });
});
