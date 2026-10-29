// What an evidence clip looks like to the person reviewing a flag — pure functions, so the
// wording and the arithmetic are tested without a browser.
//
// A clip is evidence for a human decision, never a verdict: every state below says plainly what
// exists and what does not, including when the video cannot be shown.

const DATE = { day: 'numeric', month: 'short', year: 'numeric' };

const day = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, DATE) : '');

/** "0:05", "1:02": a position in a clip, as a video player shows it. */
export function secondsLabel(seconds) {
  const whole = Math.max(0, Math.round(seconds ?? 0));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}

/**
 * The one thing to show about a flag's clip, and whether it can be played.
 * `kind` is one of: none, withheld, processing, failed, expired, ready.
 */
export function clipView(clip) {
  if (!clip) return { kind: 'none', text: 'No clip was recorded for this flag.' };
  if (!clip.can_watch) {
    return {
      kind: 'withheld',
      text: "Only this student's own instructor and the university's directors can watch this clip.",
    };
  }
  switch (clip.status) {
    case 'processing':
      return {
        kind: 'processing',
        text: 'Clip processing — it appears here once the moment is over and the video is ready.',
      };
    case 'failed':
      return {
        kind: 'failed',
        text: `The clip could not be made: ${clip.failure_reason ?? 'no reason was recorded.'}`,
      };
    case 'expired':
      return {
        kind: 'expired',
        text: `The clip was deleted on ${day(clip.purged_at)}, when its retention period ended.`,
      };
    case 'ready':
      return { kind: 'ready', text: `Clip, ${secondsLabel(clip.duration_seconds)} long` };
    default:
      return { kind: 'none', text: 'No clip was recorded for this flag.' };
  }
}

/** Where the flagged moment sits on the clip's timeline, as a percentage of its length. */
export function markerPercent(clip) {
  const duration = clip?.duration_seconds;
  if (!duration || clip.marker_seconds == null) return null;
  return Math.min(100, Math.max(0, (clip.marker_seconds / duration) * 100));
}

/** "Kept until 13 Dec 2026": when the retention purge deletes it (it changes with the review). */
export function keptUntil(clip) {
  return clip?.purge_after ? `Kept until ${day(clip.purge_after)}` : '';
}

/** The authenticated stream for one flag's clip. Not a shareable link: it needs the token. */
export function streamPath(examId, eventId) {
  return `/api/exams/${examId}/events/${eventId}/clip/stream`;
}

/** The total size from `Content-Range: bytes 0-99/12345`, or null when the server sent none. */
export function totalFromContentRange(header) {
  const match = /\/(\d+)\s*$/.exec(header ?? '');
  return match ? Number(match[1]) : null;
}

/**
 * The recording notice for the exam start screen, from the server's policy — never from
 * numbers written into the page. Says what is kept and for how long; claims nothing more.
 */
export function recordingNotice(policy) {
  if (!policy) {
    return [
      'This exam is recorded for integrity review: when something is flagged, a short video of ' +
        'that moment is kept for you to watch before you confirm or dismiss the flag.',
    ];
  }
  if (!policy.enabled) {
    return ['Evidence clips are turned off on this server: nothing from the cameras is kept.'];
  }
  const where =
    policy.scope === 'zone' ? "the flagged student's seat and a margin around it" : 'the whole camera view';
  const lines = [
    `This exam is recorded for integrity review. When something is flagged, Mrsad keeps a short ` +
      `video of that moment — from about ${policy.pre_roll_seconds} s before to ` +
      `${policy.post_roll_seconds} s after, at most ${policy.max_seconds} s — showing ${where}, ` +
      'for you to watch before you confirm or dismiss the flag. Nothing else from the cameras is kept.',
    `Clips stay inside Mrsad: they are never emailed or sent by WhatsApp. A dismissed flag's clip ` +
      `is deleted ${policy.retention_dismissed_days} days after the dismissal; any other clip ` +
      `${policy.retention_kept_days} days after the flag is confirmed, or after it was recorded if ` +
      'nobody reviews it.',
  ];
  if (!policy.encoder_available) {
    lines.push(
      'Clips cannot be made on this server right now (its video encoder is missing), so flags ' +
        'will have no clip. The flags themselves still work.',
    );
  }
  return lines;
}
