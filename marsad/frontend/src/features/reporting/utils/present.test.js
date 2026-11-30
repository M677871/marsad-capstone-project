import { describe, expect, it } from 'vitest';

import { cellDetails, cellView, eventLabel, longDate, markedBy, percent, shiftDay, todayIn } from './present.js';

const AI_PRESENT = {
  status: 'present',
  overridden: false,
  review_status: 'unreviewed',
  marked_by: 'ai',
  marked_by_name: null,
  confidence: 0.912,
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
const OVERRIDE = { ...FINALIZE_ABSENT, status: 'present', overridden: true, review_status: 'overridden' };
const COLUMN = {
  session_date: '2026-09-21',
  start_time: '2026-09-21T05:00:00Z',
  finalized: true,
};

describe('matrix cells', () => {
  it('gives every state a symbol and words, never colour alone', () => {
    const states = [
      cellView(AI_PRESENT, { inSession: true, finalized: true }),
      cellView(FINALIZE_ABSENT, { inSession: true, finalized: true }),
      cellView(OVERRIDE, { inSession: true, finalized: true }),
      cellView(null, { inSession: true, finalized: false }),
      cellView(null, { inSession: true, finalized: true }),
    ];
    for (const view of states) {
      expect(view.symbol).not.toBe('');
      expect(view.text.length).toBeGreaterThan(3);
    }
    expect(states.map((v) => v.kind)).toEqual(['present', 'absent', 'overridden-present', 'pending', 'none']);
  });

  it('tells an override from an absence Finalize recorded', () => {
    expect(cellView(OVERRIDE, { inSession: true, finalized: true }).text).toMatch(/overridden/);
    expect(cellView(FINALIZE_ABSENT, { inSession: true, finalized: true }).text).toBe('Absent');
  });

  it('says a draft session has not seen somebody yet, rather than calling them absent', () => {
    expect(cellView(null, { inSession: true, finalized: false }).text).toMatch(/Not seen yet/);
  });

  it('leaves a student out of a session their section was not in', () => {
    expect(cellView(null, { inSession: false, finalized: true }).text).toMatch(/Not in this session/);
  });

  it('explains a cell: time, confidence and who marked it', () => {
    const lines = cellDetails(AI_PRESENT, COLUMN);
    expect(lines.some((line) => line.startsWith('Recorded'))).toBe(true);
    expect(lines).toContain('Confidence 91%');
    expect(lines).toContain('Marked by AI');
    expect(cellDetails(OVERRIDE, COLUMN)).toContain('Marked by Instructor (Ian One)');
  });

  it('warns that a draft column is not counted', () => {
    expect(cellDetails(AI_PRESENT, { ...COLUMN, finalized: false })).toContain(
      'Draft session — not counted until finalized',
    );
  });
});

describe('report values', () => {
  it('shows an unknowable rate as a dash, not 0%', () => {
    expect(percent(null)).toBe('—');
    expect(percent(0.5)).toBe('50%');
  });

  it('names who set a record', () => {
    expect(markedBy(null)).toBe('—');
    expect(markedBy({ marked_by: 'instructor', marked_by_name: null })).toBe('Instructor');
  });

  it('describes what a camera saw without accusing anybody', () => {
    const words = ['phone_detected', 'multiple_persons', 'face_not_visible'].map(eventLabel).join(' ');
    expect(words).not.toMatch(/cheat|violation|caught|guilty/i);
  });
});

describe('the days a report is about', () => {
  // 22:30 UTC on 29 November is already 30 November in Beirut (UTC+2).
  const lateEvening = new Date('2026-11-29T22:30:00Z');

  it('takes today in the university’s timezone, not in UTC', () => {
    expect(todayIn('Asia/Beirut', lateEvening)).toBe('2026-11-30');
    expect(todayIn('UTC', lateEvening)).toBe('2026-11-29');
  });

  it('falls back to the browser’s own day for a timezone it does not know', () => {
    expect(todayIn('Not/A_Zone', lateEvening)).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(todayIn(undefined, lateEvening)).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it('steps whole calendar days, across months and daylight saving', () => {
    expect(shiftDay('2026-03-01', -1)).toBe('2026-02-28');
    expect(shiftDay('2026-03-28', 1)).toBe('2026-03-29');
    expect(shiftDay('2026-12-31', 1)).toBe('2027-01-01');
  });

  it('spells a day out with its weekday', () => {
    expect(longDate('2026-11-30')).toMatch(/Monday/);
    expect(longDate('2026-11-30')).toMatch(/30/);
  });
});
