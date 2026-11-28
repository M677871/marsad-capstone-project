import { Link } from 'react-router';

import { SessionCard as SharedSessionCard } from '../../../shared/ui/SessionCard.jsx';

export function SessionCard({ session, now, canTakeAttendance = false }) {
  const inProgress = session.state === 'in_progress';
  return (
    <SharedSessionCard
      session={session}
      now={now}
      action={
        canTakeAttendance &&
        inProgress && (
          <Link className="button primary" to="/attendance">
            Take attendance
          </Link>
        )
      }
    />
  );
}
