import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { Card, ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import {
  ATTENDANCE_KEY,
  startAttendanceSession,
  useCurrentSession,
} from '../services/attendance.service.js';
import LiveAttendance from '../components/LiveAttendance.jsx';
import { ExtraSessions } from '../components/ExtraSessions.jsx';
import { PendingFinalization } from '../components/PendingFinalization.jsx';

/**
 * Spec §4.11 C: the system works out what is happening right now. There is deliberately no
 * course picker — when nothing matches, the page says so and offers nothing to take attendance
 * for.
 */
export default function Attendance() {
  const { me, request } = useAuth();
  const queryClient = useQueryClient();
  const [started, setStarted] = useState(null);
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const current = useCurrentSession(isTeaching);

  const startSession = useMutation({
    mutationFn: (sessionKey) => startAttendanceSession(request, sessionKey),
    onSuccess: (data) => setStarted(data.session.id),
  });

  if (!isTeaching) {
    return (
      <>
        <h1>Attendance</h1>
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
      <h1>Attendance</h1>
      <ErrorMessage error={current.error} />

      <SectionLabel>Right now</SectionLabel>
      {current.isLoading && <p>Checking the schedule…</p>}
      {current.isSuccess && !session && (
        <p className="notice">There is no session scheduled right now.</p>
      )}
      {session && (
        <Card>
          <StatusPill tone="success">In progress</StatusPill>
          <h3>
            {session.course.course_code} — {session.course.course_name}
          </h3>
          <p className="meta">
            {session.start_time}–{session.end_time}
            {' · '}
            {session.sections.length > 1
              ? `Sections ${session.sections.map((s) => s.section_name).join(', ')}`
              : `Section ${session.sections[0].section_name}`}
            {session.rooms.length > 0 && ` · ${session.rooms.join(', ')}`}
            {session.source === 'adhoc' && ' · extra session'}
          </p>
          {current.data.other_matches > 0 && (
            <p className="meta">
              {current.data.other_matches} other session
              {current.data.other_matches > 1 ? 's' : ''} also overlap this time.
            </p>
          )}
          {!started && (
            <button
              type="button"
              className="primary"
              onClick={() => startSession.mutate(session.key)}
              disabled={startSession.isPending}
            >
              {startSession.isPending ? 'Starting…' : 'Take attendance'}
            </button>
          )}
        </Card>
      )}

      {started && (
        <LiveAttendance
          sessionId={started}
          onClosed={() => {
            setStarted(null);
            queryClient.invalidateQueries({ queryKey: ATTENDANCE_KEY });
          }}
        />
      )}

      <PendingFinalization onOpen={setStarted} openId={started} />
      <ExtraSessions />
    </>
  );
}
