import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, Loading, Note, PageHeader, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { AttendanceFinalized, SessionCard } from '../../../shared/ui/SessionCard.jsx';
import {
  ATTENDANCE_KEY,
  startAttendanceSession,
  useCurrentSession,
} from '../services/attendance.service.js';
import LiveAttendance from '../components/LiveAttendance.jsx';
import { ExtraSessions } from '../components/ExtraSessions.jsx';
import { NoSessionNow } from '../components/NoSessionNow.jsx';
import { PendingFinalization } from '../components/PendingFinalization.jsx';
import '../styles/attendance.css';

export default function Attendance() {
  const { me, request } = useAuth();
  const queryClient = useQueryClient();
  const [started, setStarted] = useState(null);
  const [finalized, setFinalized] = useState(false);
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const current = useCurrentSession(isTeaching);

  const startSession = useMutation({
    mutationFn: (sessionKey) => startAttendanceSession(request, sessionKey),
    onSuccess: (data) => {
      setFinalized(false);
      setStarted(data.session.id);
    },
  });

  if (!isTeaching) {
    return (
      <>
        <PageHeader title="Attendance" />
        <p className="notice">
          Your attendance is recorded automatically by your instructor&apos;s classroom camera. You
          do not need to do anything, and your own records will appear under Reports.
        </p>
      </>
    );
  }

  const session = current.data?.session ?? null;
  return (
    <>
      <PageHeader
        title="Attendance"
        subtitle="Marsad picks the class happening now from your timetable. Start it, let the classroom camera take the register, then review and finalize."
      />
      <ErrorMessage error={current.error ?? startSession.error} />
      {finalized && !started && (
        <Note severity="success">
          <strong>Attendance finalized.</strong> Its absences are now recorded and count towards
          the course&apos;s thresholds.
        </Note>
      )}

      <section className="attendance-block" aria-label="Right now">
        <SectionLabel>Right now</SectionLabel>
        {current.isLoading && (
          <Loading shape="cards" rows={1}>
            Checking the schedule…
          </Loading>
        )}
        {current.isSuccess && !session && <NoSessionNow />}
        {session && (
          <SessionCard
            session={session}
            now={current.data.now}
            state="in_progress"
            showInstructor={false}
            action={
              !started &&
              (session.attendance?.status === 'finalized' ? (
                <AttendanceFinalized sessionId={session.attendance.session_id} />
              ) : (
                <button
                  type="button"
                  className="primary"
                  onClick={() => startSession.mutate(session.key)}
                  disabled={startSession.isPending}
                >
                  {startSession.isPending ? 'Starting…' : 'Take attendance'}
                </button>
              ))
            }
          >
            {current.data.other_matches > 0 && (
              <p className="meta">
                {current.data.other_matches} other session
                {current.data.other_matches > 1 ? 's' : ''} also overlap this time.
              </p>
            )}
          </SessionCard>
        )}
      </section>

      {started && (
        <LiveAttendance
          sessionId={started}
          onClosed={() => {
            setStarted(null);
            setFinalized(true);
            queryClient.invalidateQueries({ queryKey: ATTENDANCE_KEY });
          }}
        />
      )}

      <PendingFinalization onOpen={setStarted} openId={started} />
      <ExtraSessions />
    </>
  );
}
