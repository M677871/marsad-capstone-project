import { describe, expect, it } from 'vitest';

import {
  clipView,
  keptUntil,
  markerPercent,
  recordingNotice,
  secondsLabel,
  streamPath,
  totalFromContentRange,
} from './clip-state.js';

const READY = {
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

describe('a flag’s clip, as its reviewer sees it', () => {
  it('names every state in words', () => {
    expect(clipView(null)).toEqual({ kind: 'none', text: 'No clip was recorded for this flag.' });
    expect(clipView({ ...READY, status: 'processing' }).text).toMatch(/^Clip processing/);
    expect(clipView({ ...READY, status: 'failed', failure_reason: 'ffmpeg failed' }).text).toBe(
      'The clip could not be made: ffmpeg failed',
    );
    expect(
      clipView({ ...READY, status: 'expired', purged_at: '2026-12-20T09:30:00Z' }).text,
    ).toMatch(/^The clip was deleted on .*2026, when its retention period ended\.$/);
    expect(clipView(READY)).toEqual({ kind: 'ready', text: 'Clip, 0:10 long' });
  });

  it('withholds the video from anyone who may not watch it, whatever its state', () => {
    for (const status of ['ready', 'processing', 'failed', 'expired']) {
      const view = clipView({ ...READY, status, can_watch: false });
      expect(view.kind).toBe('withheld');
      expect(view.text).toMatch(/own instructor and the university's directors/);
    }
  });

  it('marks the flagged moment where it is on the timeline', () => {
    expect(markerPercent(READY)).toBe(50);
    expect(markerPercent({ ...READY, marker_seconds: 0 })).toBe(0);
    expect(markerPercent({ ...READY, marker_seconds: 12 })).toBe(100);
    expect(markerPercent({ ...READY, duration_seconds: null })).toBeNull();
  });

  it('shows positions as a player does', () => {
    expect(secondsLabel(5)).toBe('0:05');
    expect(secondsLabel(62.4)).toBe('1:02');
    expect(secondsLabel(null)).toBe('0:00');
  });

  it('says how long the evidence is kept', () => {
    expect(keptUntil(READY)).toMatch(/^Kept until .*2026$/);
  });

  it('reads the clip size from Content-Range', () => {
    expect(totalFromContentRange('bytes 0-99/12345')).toBe(12345);
    expect(totalFromContentRange(null)).toBeNull();
  });

  it('streams through the authenticated API path, with nothing secret in it', () => {
    expect(streamPath('exam-1', 'ev-1')).toBe('/api/exams/exam-1/events/ev-1/clip/stream');
  });
});

describe('the recording notice on the exam start screen', () => {
  it('takes every number from the server, none from the page', () => {
    const text = recordingNotice({
      ...POLICY,
      pre_roll_seconds: 4,
      post_roll_seconds: 6,
      max_seconds: 30,
      retention_dismissed_days: 3,
      retention_kept_days: 60,
    }).join(' ');
    expect(text).toMatch(/about 4 s before to 6 s after, at most 30 s/);
    expect(text).toMatch(/deleted 3 days after the dismissal/);
    expect(text).toMatch(/60 days after the flag is confirmed/);
  });

  it('says the exam is recorded for integrity review, and claims nothing beyond it', () => {
    const text = recordingNotice(POLICY).join(' ');
    expect(text).toMatch(/recorded for integrity review/);
    expect(text).toMatch(/flagged student's seat/);
    expect(text).toMatch(/never emailed or sent by WhatsApp/);
    expect(text).not.toMatch(/complian|GDPR|lawful|legal/i);
    expect(text).not.toMatch(/cheat|violation|caught/i);
  });

  it('says so when the whole camera view is kept instead of a seat', () => {
    expect(recordingNotice({ ...POLICY, scope: 'full' }).join(' ')).toMatch(/the whole camera view/);
  });

  it('says plainly when clips are off, or cannot be made', () => {
    expect(recordingNotice({ ...POLICY, enabled: false })).toEqual([
      'Evidence clips are turned off on this server: nothing from the cameras is kept.',
    ]);
    expect(recordingNotice({ ...POLICY, encoder_available: false }).join(' ')).toMatch(
      /flags will have no clip/,
    );
  });

  it('still tells people the exam is recorded when the policy cannot be loaded', () => {
    expect(recordingNotice(undefined).join(' ')).toMatch(/recorded for integrity review/);
  });
});
