import { useAuth } from '../../../shared/auth/context.js';
import DropPrompts from '../../automation/components/DropPrompts.jsx';
import { ErrorMessage, SectionLabel } from '../../../shared/components/Pieces.jsx';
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

/**
 * Spec §4.11 D: today only, and a session disappears the moment it ends. On a day with nothing
 * scheduled the page is genuinely empty — no placeholder card, no empty-state illustration.
 */
export default function Dashboard() {
  const { me } = useAuth();
  const today = useToday();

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
          <SectionLabel>Today</SectionLabel>
          {today.data.sessions.map((session) => (
            <SessionCard key={session.key} session={session} />
          ))}
        </section>
      )}
    </>
  );
}
