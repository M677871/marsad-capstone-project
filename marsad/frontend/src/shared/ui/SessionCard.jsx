import { Link } from 'react-router';

import { Icon } from './Icon.jsx';
import { Card, StatusBadge } from './Pieces.jsx';

// One class session, drawn the same on the Dashboard and on Attendance: what state it is in, the
// course, when (bold, with a countdown that turns amber in the last few minutes), where and who,
// and the one action at the bottom of the card.

const URGENT_MINUTES = 5;

const STATE = {
  in_progress: { severity: 'success', label: 'In progress' },
  upcoming: { severity: 'info', label: 'Upcoming' },
  finished: { severity: 'neutral', label: 'Finished' },
};

function duration(minutes) {
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

function relativeTime(session, now, state = session.state) {
  if (!now) return null;
  const inProgress = state === 'in_progress';
  const target = Date.parse(inProgress ? session.ends_at : session.starts_at);
  const minutes = Math.ceil((target - Date.parse(now)) / 60_000);
  if (Number.isNaN(minutes) || state === 'finished') return null;
  const urgent = !inProgress && minutes <= URGENT_MINUTES;
  if (minutes <= 0) return { text: inProgress ? 'ending now' : 'starting now', urgent };
  return { text: `${inProgress ? 'ends' : 'starts'} in ${duration(minutes)}`, urgent };
}

// A meeting whose attendance is finalized is closed for good: the card says so and leads to its
// register, instead of offering to take attendance a second time.
export function AttendanceFinalized({ sessionId }) {
  return (
    <div className="attendance-finalized">
      <StatusBadge severity="success">Attendance finalized</StatusBadge>
      <Link className="button" to={`/reports/sessions/${sessionId}`}>
        View attendance
      </Link>
    </div>
  );
}

export function SessionCard({ session, now, state = session.state, showInstructor = true, children, action }) {
  const look = STATE[state] ?? STATE.upcoming;
  const when = relativeTime(session, now, state);
  const sections = session.sections.map((s) => s.section_name).join(', ');
  return (
    <Card className={`session-card ${state ?? ''}`.trim()}>
      <div className="session-tags">
        <StatusBadge severity={look.severity}>{look.label}</StatusBadge>
        {session.source === 'adhoc' && (
          <StatusBadge severity="info" icon="calendar" className="tag">
            Extra session
          </StatusBadge>
        )}
      </div>
      <h3>
        {session.course.course_code} — {session.course.course_name}
      </h3>
      <p className="session-time">
        <span className="session-range">
          {session.start_time}–{session.end_time}
        </span>
        {when && (
          <span className={`session-relative ${when.urgent ? 'urgent' : ''}`.trim()}>
            {when.urgent && <Icon name="clock" size={14} />}
            {when.text}
          </span>
        )}
      </p>
      <ul className="meta meta-list">
        <li>{session.sections.length > 1 ? `Sections ${sections}` : `Section ${sections}`}</li>
        {session.rooms.length > 0 && <li>{session.rooms.join(', ')}</li>}
        {showInstructor && session.instructor && <li>{session.instructor.name}</li>}
      </ul>
      {children}
      {action && <div className="card-actions">{action}</div>}
    </Card>
  );
}
