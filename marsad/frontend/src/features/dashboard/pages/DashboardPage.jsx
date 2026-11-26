import { useAuth } from '../../../shared/auth/context.js';
import DropPrompts from '../components/DropPrompts.jsx';
import { ErrorMessage, Loading, SectionLabel } from '../../../shared/ui/Pieces.jsx';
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

function longDate(isoDate) {
  if (!isoDate) return null;
  const parsed = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toLocaleDateString(undefined, {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    timeZone: 'UTC',
  });
}

export default function Dashboard() {
  const { me } = useAuth();
  const today = useToday();
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';
  const dateLabel = longDate(today.data?.date);

  return (
    <>
      <h1 className="greeting">
        {greeting()}, {displayName(me)}.
      </h1>
      <ErrorMessage error={today.error} />
      {today.isLoading && <Loading>Checking today’s schedule…</Loading>}
      <DropPrompts />
      {today.data?.sessions.length > 0 && (
        <section aria-label="Today">
          <SectionLabel>Today{dateLabel && ` · ${dateLabel}`}</SectionLabel>
          <div className="session-grid">
            {today.data.sessions.map((session) => (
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
    </>
  );
}
