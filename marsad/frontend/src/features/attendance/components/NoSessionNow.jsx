import { useTodaySchedule } from '../services/attendance.service.js';
import { startsIn } from '../utils/schedule-time.js';

/**
 * The empty "right now": says so plainly (spec §4.11 C offers no course picker), then what comes
 * next today, and where to go when the class is outside the timetable.
 */
export function NoSessionNow() {
  const today = useTodaySchedule();
  const upcoming = (today.data?.sessions ?? [])
    .filter((session) => session.state === 'upcoming')
    .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));
  const next = upcoming[0];
  const when = next ? startsIn(next.starts_at, today.data?.now) : null;

  return (
    <div className="card empty-now">
      <p className="empty-now-title">There is no session scheduled right now.</p>
      {next ? (
        <p className="empty-now-next">
          <span className="section-label">Next today</span>
          <span>
            <strong>
              {next.course.course_code} — {next.course.course_name}
            </strong>{' '}
            <span className="meta">
              {next.start_time}–{next.end_time}
              {when && ` · ${when}`}
            </span>
          </span>
        </p>
      ) : (
        today.isSuccess && <p className="meta">Nothing else is scheduled for you today.</p>
      )}
      <p className="meta">
        Teaching outside the timetable? <a href="#extra-sessions">Add an extra session</a> and it
        will appear here when it starts.
      </p>
    </div>
  );
}
