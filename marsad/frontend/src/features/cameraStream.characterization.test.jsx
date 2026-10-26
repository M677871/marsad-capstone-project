// Characterization tests for the shared camera-stream hook (refactor item: useCameraStream).
//
// Written before the hook existed, against the three pages that each carried their own copy of the
// camera-stream glue: live attendance, the live exam view, and the paired room-camera station.
// They pass against that old code and then run unmodified against the hook. They drive the real
// pages with a fake webcam and a scripted /ws/camera socket, and pin what the glue does:
// credentials and binding, the status shown, what each ack does, errors, the end of a session,
// pausing, and releasing the camera and the socket when the page goes away.
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { BRANDING, INSTRUCTOR_ME, SESSION, mockApi, renderApp, sisSession } from '../test/utils.jsx';

// -- fakes -------------------------------------------------------------------------------------

class FakeSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  static all = [];

  constructor(url) {
    this.url = url;
    this.readyState = FakeSocket.CONNECTING;
    this.sent = [];
    this.closed = false;
    FakeSocket.all.push(this);
  }

  send(data) {
    this.sent.push(typeof data === 'string' ? JSON.parse(data) : { frame: data.byteLength });
  }

  close() {
    this.closed = true;
    this.readyState = FakeSocket.CLOSED;
  }

  addEventListener() {}
  removeEventListener() {}

  // What the server does, scripted by the test.
  open() {
    this.readyState = FakeSocket.OPEN;
    this.onopen?.();
  }

  receive(message) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
}

const cameraSocket = () => FakeSocket.all.find((socket) => socket.url.endsWith('/ws/camera'));
const frames = (socket) => socket.sent.filter((message) => 'frame' in message).length;

let tracks;
const descriptors = {};

beforeEach(() => {
  FakeSocket.all = [];
  tracks = [];
  vi.stubGlobal('WebSocket', FakeSocket);
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      getUserMedia: vi.fn(async () => {
        const track = { stop: vi.fn() };
        tracks.push(track);
        return { getTracks: () => [track] };
      }),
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
    callback({ arrayBuffer: async () => new ArrayBuffer(16) }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  delete navigator.mediaDevices;
  for (const [name, descriptor] of Object.entries(descriptors)) {
    if (descriptor) Object.defineProperty(HTMLVideoElement.prototype, name, descriptor);
    else delete HTMLVideoElement.prototype[name];
  }
});

// -- the three pages ------------------------------------------------------------------------------

const SESSION_ID = 'sess-1';
const EXAM_ID = 'exam-1';

const attendanceState = {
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
    roster_count: 1,
    accepting_frames: true,
  },
  roster: [{ student_id: 'st-1', name: 'Sara Nassar', student_number: 'S001', section_id: 's-1' }],
  records: [],
  suggestions: [],
  not_yet_seen: [{ student_id: 'st-1', name: 'Sara Nassar', student_number: 'S001', section_id: 's-1' }],
  cameras: 0,
  frames_processed: 0,
};

const examState = {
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
    roster_count: 1,
    present_count: 0,
    absent_count: 0,
    pending_count: 1,
    accepting_frames: true,
  },
  students: [],
  events: [],
  cameras: [],
  frames_processed: 0,
};

const signedIn = {
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
};

const PAGES = {
  attendance: {
    async open(user) {
      const api = mockApi({
        ...signedIn,
        'GET /api/attendance/current': [200, { now: '2026-09-21T05:30:00Z', session: SESSION, other_matches: 0 }],
        'GET /api/sections': [200, []],
        'GET /api/adhoc-sessions': [200, []],
        'GET /api/attendance/pending-finalization': [200, []],
        'POST /api/attendance/sessions': [201, attendanceState],
        [`GET /api/attendance/sessions/${SESSION_ID}`]: [200, attendanceState],
      });
      const view = renderApp('/attendance', { session: sisSession });
      await user.click(await screen.findByRole('button', { name: 'Take attendance' }));
      await screen.findByRole('region', { name: 'Taking attendance' });
      return { api, view };
    },
    start: 'Start camera',
    pause: 'Pause camera',
    handshake: [
      { type: 'auth', token: 'sis-token' },
      { type: 'bind', session_id: SESSION_ID, session_kind: 'attendance' },
    ],
    ack: { type: 'ack', processed: true, faces: 2, marked: ['st-1'], suggested: [], unmatched: 0 },
    ackShown: /2 faces in the last frame/,
    refreshPath: `/api/attendance/sessions/${SESSION_ID}`,
  },
  exam: {
    async open(user) {
      const api = mockApi({
        ...signedIn,
        'GET /api/sections': [200, []],
        'GET /api/exams': [200, [examState.exam]],
        'GET /api/exams/awaiting-review': [200, []],
        [`GET /api/exams/${EXAM_ID}`]: [200, examState],
        [`GET /api/exams/${EXAM_ID}/camera-codes`]: [200, []],
      });
      const view = renderApp('/proctoring', { session: sisSession });
      await user.click(await screen.findByRole('button', { name: 'Open' }));
      await screen.findByRole('region', { name: 'Exam' });
      return { api, view };
    },
    start: 'Start camera',
    pause: 'Pause camera',
    handshake: [
      { type: 'auth', token: 'sis-token' },
      { type: 'bind', session_id: EXAM_ID, session_kind: 'exam' },
    ],
    ack: { type: 'ack', processed: true, faces: 1, people: 3, phones: 0, arrived: ['st-1'], events_opened: 0, pending: 0 },
    ackShown: /3 people in the last frame/,
    refreshPath: `/api/exams/${EXAM_ID}`,
  },
  station: {
    async open(user) {
      const api = mockApi({
        'POST /api/exams/pair': [
          200,
          { exam_id: EXAM_ID, label: 'Back of hall', status: 'pre_attendance', scheduled_end: '2026-09-21T11:00:00Z' },
        ],
      });
      const view = renderApp('/camera');
      await user.type(await screen.findByLabelText('Pairing code'), 'ABCD2345');
      await user.click(screen.getByRole('button', { name: 'Pair' }));
      await screen.findByText('Back of hall');
      return { api, view };
    },
    start: 'Start streaming',
    pause: 'Stop',
    handshake: [{ type: 'camera_code', code: 'ABCD2345' }],
    ack: { type: 'ack', processed: true, faces: 1, people: 4, phones: 0, arrived: [], events_opened: 0, pending: 0 },
    ackShown: /1 frames sent · 4 people in the last frame/,
    refreshPath: null,
  },
};

async function startStreaming(page) {
  const user = userEvent.setup();
  const opened = await page.open(user);
  await user.click(screen.getByRole('button', { name: page.start }));
  await waitFor(() => expect(cameraSocket()).toBeTruthy());
  const socket = cameraSocket();
  act(() => socket.open());
  act(() => socket.receive({ type: 'bound', kind: 'x', session_id: 'x', camera_id: 'x', model_version: 'm' }));
  await waitFor(() => expect(frames(socket)).toBe(1));
  return { ...opened, user, socket };
}

describe.each(Object.entries(PAGES))('the %s camera', (name, page) => {
  it('starts the webcam, then sends its credentials and binds before any frame', async () => {
    const user = userEvent.setup();
    await page.open(user);
    await user.click(screen.getByRole('button', { name: page.start }));
    await waitFor(() => expect(cameraSocket()).toBeTruthy());
    expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledTimes(1);
    if (name !== 'station') expect(screen.getByText('Connecting…')).toBeInTheDocument();
    const socket = cameraSocket();
    act(() => socket.open());
    expect(socket.sent).toEqual(page.handshake);
    expect(frames(socket)).toBe(0);
  });

  it('streams once bound: one frame, then each ack is shown', async () => {
    const { api, socket } = await startStreaming(page);
    expect(screen.getByRole('button', { name: page.pause })).toBeInTheDocument();
    const before = page.refreshPath ? api.calls.filter((call) => call.path === page.refreshPath).length : 0;
    act(() => socket.receive(page.ack));
    expect(await screen.findByText(page.ackShown)).toBeInTheDocument();
    if (page.refreshPath) {
      await waitFor(() =>
        expect(api.calls.filter((call) => call.path === page.refreshPath).length).toBeGreaterThan(before),
      );
    }
  });

  it('pausing closes the socket and releases the webcam', async () => {
    const { user, socket } = await startStreaming(page);
    await user.click(screen.getByRole('button', { name: page.pause }));
    expect(socket.closed).toBe(true);
    expect(tracks[0].stop).toHaveBeenCalled();
    expect(screen.getByRole('button', { name: page.start })).toBeInTheDocument();
  });

  it('shows an error the server sends, and offers to start again', async () => {
    const { socket } = await startStreaming(page);
    act(() => socket.receive({ type: 'error', code: 'model_unavailable', message: 'The model is not loaded' }));
    expect(await screen.findByText('The model is not loaded')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: page.start })).toBeInTheDocument();
  });

  it('stops the webcam when the session closes', async () => {
    const { socket } = await startStreaming(page);
    act(() => socket.receive({ type: 'session_closed' }));
    await waitFor(() => expect(tracks[0].stop).toHaveBeenCalled());
    expect(screen.getByRole('button', { name: page.start })).toBeInTheDocument();
    if (name === 'station') expect(screen.getByText('exam ended')).toBeInTheDocument();
  });

  it('leaving the page closes the socket and releases the webcam', async () => {
    const { view, socket } = await startStreaming(page);
    view.unmount();
    expect(socket.closed).toBe(true);
    expect(tracks[0].stop).toHaveBeenCalled();
  });
});
