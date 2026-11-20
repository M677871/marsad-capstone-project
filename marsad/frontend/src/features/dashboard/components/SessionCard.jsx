import { Link } from 'react-router';

import { Card, StatusPill } from '../../../shared/ui/Pieces.jsx';

function duration(minutes) {
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

/** "starts in 2 h 5 min" / "ends in 25 min", measured from the server's clock, not the browser's. */
function relativeTime(session, now) {
  if (!now) return null;
  const inProgress = session.state === 'in_progress';
  const target = Date.parse(inProgress ? session.ends_at : session.starts_at);
  const minutes = Math.ceil((target - Date.parse(now)) / 60_000);
  if (Number.isNaN(minutes)) return null;
  if (minutes <= 0) return inProgress ? 'ending now' : 'starting now';
  return `${inProgress ? 'ends' : 'starts'} in ${duration(minutes)}`;
}

export function SessionCard({ session, now, canTakeAttendance = false }) {
  const sections = session.sections.map((s) => s.section_name).join(', ');
  const inProgress = session.state === 'in_progress';
  const when = relativeTime(session, now);
  return (
    <Card>
      <StatusPill tone={inProgress ? 'success' : 'neutral'}>
        {inProgress ? 'In progress' : 'Upcoming'}
      </StatusPill>
      <h3>
        {session.course.course_code} — {session.course.course_name}
      </h3>
      <p className="session-time">
        {session.start_time}–{session.end_time}
        {when && <span className="session-relative"> · {when}</span>}
      </p>
      <p className="meta">
        {session.sections.length > 1 ? `Sections ${sections}` : `Section ${sections}`}
        {session.rooms.length > 0 && ` · ${session.rooms.join(', ')}`}
        {session.instructor && ` · ${session.instructor.name}`}
        {session.source === 'adhoc' && ' · extra session'}
      </p>
      {canTakeAttendance && inProgress && (
        <div className="card-actions">
          <Link className="button primary" to="/attendance">
            Take attendance
          </Link>
        </div>
      )}
    </Card>
  );
}
