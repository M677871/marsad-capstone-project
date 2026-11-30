export const EVENT_LABEL = {
  face_not_visible: 'Face not visible',
  multiple_persons: 'More than one person',
  phone_detected: 'Phone',
  instructor_flag: 'Flagged by an instructor',
};

export const REVIEW_LABEL = {
  unreviewed: 'unreviewed',
  confirmed: 'confirmed',
  dismissed: 'dismissed',
};

export const THRESHOLD = {
  ok: { label: 'Below warning', tone: 'neutral' },
  warning: { label: 'At warning', tone: 'warning' },
  drop: { label: 'At drop threshold', tone: 'danger' },
};

export const SESSION_STATUS_TONE = { finalized: 'success', ended: 'warning', active: 'neutral' };
export const SESSION_STATUS_TEXT = {
  finalized: 'finalized',
  ended: 'ended, not finalized',
  active: 'in progress',
};

export const PROMPT_LABEL = {
  pending: 'Awaiting decision',
  yes: 'Dropped (Yes)',
  no: 'Kept (No)',
  sis_failed: 'Drop failed in the SIS',
};

export const percent = (rate) =>
  rate === null || rate === undefined ? '—' : `${Math.round(rate * 100)}%`;

export const when = (iso) => {
  if (!iso) return '—';
  const moment = new Date(iso);
  const options = { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' };
  if (moment.getFullYear() !== new Date().getFullYear()) options.year = 'numeric';
  return moment.toLocaleString([], options);
};
export const onlyTime = (iso) =>
  iso ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—';
export const shortDate = (isoDate, includeYear = false) =>
  isoDate
    ? new Date(`${isoDate}T00:00:00`).toLocaleDateString([], {
      day: 'numeric',
      month: 'short',
      ...(includeYear ? { year: 'numeric' } : {}),
    })
    : '—';

// Days are the university's: today is the date in its timezone (the browser's own if that is
// unknown or this browser does not know it), as YYYY-MM-DD.
export function todayIn(timeZone, now = new Date()) {
  const parts = (zone) =>
    Object.fromEntries(
      new Intl.DateTimeFormat('en-US', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' })
        .formatToParts(now)
        .map(({ type, value }) => [type, value]),
    );
  let p;
  try {
    p = parts(timeZone || undefined);
  } catch {
    p = parts(undefined);
  }
  return `${p.year}-${p.month}-${p.day}`;
}

// A calendar day moved by whole days (no clock, so no daylight-saving surprises).
export function shiftDay(isoDate, days) {
  const moment = new Date(`${isoDate}T00:00:00Z`);
  moment.setUTCDate(moment.getUTCDate() + days);
  return moment.toISOString().slice(0, 10);
}

export const longDate = (isoDate) =>
  new Date(`${isoDate}T00:00:00Z`).toLocaleDateString([], {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });

export function cellView(cell, { inSession, finalized }) {
  if (!cell) {
    if (!inSession) return { kind: 'none', symbol: '', text: 'Not in this session’s sections' };
    return finalized
      ? { kind: 'none', symbol: '–', text: 'No record' }
      : { kind: 'pending', symbol: '·', text: 'Not seen yet (draft)' };
  }
  const present = cell.status === 'present';
  const base = present ? 'present' : 'absent';
  if (cell.overridden) {
    return {
      kind: `overridden-${base}`,
      symbol: present ? '✎✓' : '✎✗',
      text: `${present ? 'Present' : 'Absent'}, overridden by an instructor`,
    };
  }
  return { kind: base, symbol: present ? '✓' : '✗', text: present ? 'Present' : 'Absent' };
}

export function markedBy(cell) {
  if (!cell) return '—';
  if (cell.marked_by === 'ai') return 'AI';
  return cell.marked_by_name ? `Instructor (${cell.marked_by_name})` : 'Instructor';
}

export function cellDetails(cell, column) {
  const lines = [`${shortDate(column.session_date)} ${onlyTime(column.start_time)}`];
  if (!column.finalized) lines.push('Draft session — not counted until finalized');
  if (cell) {
    lines.push(`Recorded ${onlyTime(cell.timestamp)}`);
    if (cell.confidence !== null && cell.confidence !== undefined) {
      lines.push(`Confidence ${Math.round(cell.confidence * 100)}%`);
    }
    lines.push(`Marked by ${markedBy(cell)}`);
    lines.push(`Review: ${cell.review_status}`);
  }
  return lines;
}

export function eventLabel(type) {
  return EVENT_LABEL[type] ?? type;
}

export function eventConfidence(event) {
  return event.confidence != null ? `${Math.round(event.confidence * 100)}%` : '—';
}
