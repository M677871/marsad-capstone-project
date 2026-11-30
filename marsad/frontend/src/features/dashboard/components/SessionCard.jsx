import { Link } from 'react-router';

import {
  AttendanceFinalized,
  SessionCard as SharedSessionCard,
} from '../../../shared/ui/SessionCard.jsx';

export function SessionCard({ session, now, canTakeAttendance = false }) {
  const inProgress = session.state === 'in_progress';
  const finalized = session.attendance?.status === 'finalized';
  return (
    <SharedSessionCard
      session={session}
      now={now}
      action={
        canTakeAttendance &&
        inProgress &&
        (finalized ? (
          <AttendanceFinalized sessionId={session.attendance.session_id} />
        ) : (
          <Link className="button primary" to="/attendance">
            Take attendance
          </Link>
        ))
      }
    />
  );
}
