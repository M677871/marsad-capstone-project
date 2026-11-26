import { useAuth } from '../../../shared/auth/context.js';
import DropPrompts from '../components/DropPrompts.jsx';
import { ErrorMessage, SectionLabel } from '../../../shared/ui/Pieces.jsx';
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

// "Monday, 21 September". The day is the university's calendar date, so it is printed as given
// (read as UTC midnight), never shifted into the browser's timezone.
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

/**
 * Spec §4.11 D: today only, and a session disappears the moment it ends. On a day with nothing
 * scheduled the page is genuinely empty — no placeholder card, no empty-state illustration.
 */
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
      {/* Spec §4.6: a drop decision stays on the dashboard until it is answered. It renders
          nothing when there is nothing to decide, so an empty day stays empty. */}
      <DropPrompts />
      {today.data?.sessions.length > 0 && (
        <section aria-label="Today">
          <SectionLabel>Today{dateLabel && ` · ${dateLabel}`}</SectionLabel>
          {today.data.sessions.map((session) => (
            <SessionCard
              key={session.key}
              session={session}
              now={today.data.now}
              canTakeAttendance={isTeaching}
            />
          ))}
        </section>
      )}
    </>
  );
}
