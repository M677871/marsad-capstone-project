import { Icon } from '../../../shared/ui/Icon.jsx';
import { EmptyState, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { useTodaySchedule } from '../services/attendance.service.js';
import { startsIn } from '../utils/schedule-time.js';

const URGENT_MS = 5 * 60_000;

export function NoSessionNow() {
  const today = useTodaySchedule();
  const upcoming = (today.data?.sessions ?? [])
    .filter((session) => session.state === 'upcoming')
    .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));
  const next = upcoming[0];
  const when = next ? startsIn(next.starts_at, today.data?.now) : null;
  const urgent = next && Date.parse(next.starts_at) - Date.parse(today.data?.now) <= URGENT_MS;

  return (
    <div className="card empty-now">
      <EmptyState icon="clock" title="There is no session scheduled right now.">
        {next ? (
          <p className="empty-now-next">
            <SectionLabel>Next today</SectionLabel>
            <span>
              <strong>
                {next.course.course_code} — {next.course.course_name}
              </strong>{' '}
              <span className="session-range">
                {next.start_time}–{next.end_time}
              </span>
              {when && (
                <span className={`session-relative ${urgent ? 'urgent' : ''}`.trim()}>
                  {urgent && <Icon name="clock" size={14} />}
                  {when}
                </span>
              )}
            </span>
          </p>
        ) : (
          today.isSuccess && <p className="meta">Nothing else is scheduled for you today.</p>
        )}
        <p className="meta">
          Teaching outside the timetable? <a href="#extra-sessions">Add an extra session</a> and
          it will appear here when it starts.
        </p>
      </EmptyState>
    </div>
  );
}
