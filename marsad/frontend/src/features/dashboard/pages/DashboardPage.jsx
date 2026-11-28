import { Link } from 'react-router';

import { useAuth } from '../../../shared/auth/context.js';
import DropPrompts from '../components/DropPrompts.jsx';
import { EmptyState, ErrorMessage, Loading, PageHeader, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { useToday } from '../services/dashboard.service.js';
import { SessionCard } from '../components/SessionCard.jsx';

function greeting(now = new Date()) {
  const hour = now.getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

function displayName(me) {
  return me?.profile?.name?.trim() || 'there';
}

const LONG_DATE = { weekday: 'long', day: 'numeric', month: 'long' };

function longDate(isoDate) {
  if (!isoDate) return null;
  const parsed = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toLocaleDateString(undefined, { ...LONG_DATE, timeZone: 'UTC' });
}

export default function Dashboard() {
  const { me } = useAuth();
  const today = useToday();
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';
  const dateLabel = longDate(today.data?.date);
  // The university's date once the schedule has loaded; this browser's until then.
  const subtitle = dateLabel ?? new Date().toLocaleDateString(undefined, LONG_DATE);
  const sessions = today.data?.sessions ?? [];

  return (
    <>
      <PageHeader
        className="greeting"
        title={`${greeting()}, ${displayName(me)}.`}
        subtitle={subtitle}
      />
      <ErrorMessage error={today.error} />
      {today.isLoading && (
        <section aria-label="Loading today">
          <Loading shape="cards" rows={2}>
            Checking today’s schedule…
          </Loading>
        </section>
      )}
      <DropPrompts />
      {sessions.length > 0 && (
        <section aria-label="Today">
          <SectionLabel>Today{dateLabel && ` · ${dateLabel}`}</SectionLabel>
          <div className="session-grid">
            {sessions.map((session) => (
              <SessionCard
                key={session.key}
                session={session}
                now={today.data.now}
                canTakeAttendance={isTeaching}
              />
            ))}
          </div>
        </section>
      )}
      {today.isSuccess && sessions.length === 0 && (
        <EmptyState
          icon="calendar"
          title="No classes scheduled today"
          aria-label="Nothing scheduled today"
          role="region"
          actions={
            <>
              <Link className="button" to="/attendance">
                Attendance
              </Link>
              <Link className="button" to="/reports">
                Reports
              </Link>
            </>
          }
        >
          {isTeaching
            ? 'Classes appear here on the day they are taught, and leave as soon as they end. An extra session you add under Attendance shows up here too.'
            : 'Your classes appear here on the day they are taught. Your attendance record is under Reports.'}
        </EmptyState>
      )}
    </>
  );
}
