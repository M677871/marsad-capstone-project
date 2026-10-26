// How report values are shown. Every status has a text or symbol as well as a colour, so nothing
// depends on colour alone; and a proctoring event is always "flagged for review", never a verdict.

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

export const PROMPT_LABEL = {
  pending: 'Awaiting decision',
  yes: 'Dropped (Yes)',
  no: 'Kept (No)',
  sis_failed: 'Drop failed in the SIS',
};

export const percent = (rate) =>
  rate === null || rate === undefined ? '—' : `${Math.round(rate * 100)}%`;

/** A moment, compactly: "6 Oct, 15:37" — with the year only when it is not this year, so a report
 * reopened later still says when. */
export const when = (iso) => {
  if (!iso) return '—';
  const moment = new Date(iso);
  const options = { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' };
  if (moment.getFullYear() !== new Date().getFullYear()) options.year = 'numeric';
  return moment.toLocaleString([], options);
};
export const onlyTime = (iso) =>
  iso ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—';
export const shortDate = (isoDate) =>
  isoDate
    ? new Date(`${isoDate}T00:00:00`).toLocaleDateString([], { day: 'numeric', month: 'short' })
    : '—';

/**
 * One matrix cell. `cell` is the API's record (or null); `inSession` says whether the student's
 * section was part of that session; `finalized` whether the session is. Returns what to draw and
 * what to say for it.
 */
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

/** Who set a record, in words. */
export function markedBy(cell) {
  if (!cell) return '—';
  if (cell.marked_by === 'ai') return 'AI';
  return cell.marked_by_name ? `Instructor (${cell.marked_by_name})` : 'Instructor';
}

/** The hover/focus details for one cell: time detected, confidence, who marked it. */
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

/** A flag's model confidence; an instructor's own flag has none, and says so with a dash. */
export function eventConfidence(event) {
  return event.confidence != null ? `${Math.round(event.confidence * 100)}%` : '—';
}
