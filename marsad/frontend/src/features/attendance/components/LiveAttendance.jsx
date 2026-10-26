import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useState } from 'react';

import { openEventStream } from '../../../shared/api/ws.js';
import { useAuth } from '../../../shared/auth/context.js';
import { Card, ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import { useCameraStream } from '../../../shared/hooks/useCameraStream.js';
import {
  ATTENDANCE_KEY,
  answerSuggestion,
  attendanceSessionKey,
  confirmRecord,
  endAttendanceSession,
  finalizeAttendanceSession,
  overrideRecord,
  useAttendanceSession,
} from '../services/attendance.service.js';

/**
 * Taking attendance for one session (spec §4.4, plan §9.2).
 *
 * Two things this page is careful about:
 *
 *  - **Nothing here is final.** Everything the camera produces is a draft until the instructor
 *    clicks Finalize, and the page says so rather than implying the register is done.
 *  - **The instructor stays in charge.** Borderline matches appear as suggestions to accept or
 *    dismiss, every mark can be overridden, and the roster is always visible — so a student the
 *    camera never sees is a person on a list, not an absence that happened silently.
 */
export default function LiveAttendance({ sessionId, onClosed }) {
  const { request, token } = useAuth();
  const queryClient = useQueryClient();
  const [liveError, setLiveError] = useState(null);
  const [lastAck, setLastAck] = useState(null);

  const state = useAttendanceSession(sessionId);

  const refresh = useCallback(
    () => queryClient.invalidateQueries({ queryKey: attendanceSessionKey(sessionId) }),
    [queryClient, sessionId],
  );

  // Live events: marks and suggestions appear as they happen rather than on the next poll.
  useEffect(() => {
    if (!token) return undefined;
    return openEventStream({
      token,
      onEvent: (event) => {
        if (event.session_id === sessionId) refresh();
      },
      onStatus: (status, message) => {
        if (status === 'error') setLiveError(new Error(message));
      },
    });
  }, [token, sessionId, refresh]);

  const { videoRef, cameraError, streaming, startStreaming, stopStreaming } = useCameraStream({
    connection: { token, sessionId },
    onAck: (ack) => {
      setLastAck(ack);
      if (ack.marked?.length || ack.suggested?.length) refresh();
    },
    onError: setLiveError,
  });

  const end = useMutation({
    mutationFn: () => endAttendanceSession(request, sessionId),
    onSuccess: () => {
      stopStreaming();
      refresh();
    },
    onError: setLiveError,
  });

  const finalize = useMutation({
    mutationFn: () => finalizeAttendanceSession(request, sessionId),
    onSuccess: () => {
      stopStreaming();
      queryClient.invalidateQueries({ queryKey: ATTENDANCE_KEY });
      onClosed?.();
    },
    onError: setLiveError,
  });

  const override = useMutation({
    mutationFn: ({ studentId, status }) =>
      overrideRecord(request, sessionId, studentId, status),
    onSuccess: refresh,
    onError: setLiveError,
  });

  const confirmMark = useMutation({
    mutationFn: (studentId) => confirmRecord(request, sessionId, studentId),
    onSuccess: refresh,
    onError: setLiveError,
  });

  const decideSuggestion = useMutation({
    mutationFn: ({ studentId, decision }) =>
      answerSuggestion(request, sessionId, studentId, decision),
    onSuccess: refresh,
    onError: setLiveError,
  });

  if (state.isLoading) return <p>Loading the session…</p>;
  if (state.error) return <ErrorMessage error={state.error} />;

  const { session, records, suggestions, not_yet_seen: notSeen } = state.data;
  const present = records.filter((record) => record.status === 'present');
  const live = streaming === 'streaming';

  return (
    <section aria-label="Taking attendance">
      <Card>
        <StatusPill tone={session.status === 'active' ? 'success' : 'neutral'}>
          {session.status === 'active' ? 'Taking attendance' : 'Ended — not finalized'}
        </StatusPill>
        <h3>
          {session.course.course_code} — {session.course.course_name}
        </h3>
        <p className="meta">
          {present.length} of {session.roster_count} seen so far
          {session.status === 'active' && lastAck ? ` · ${lastAck.faces} faces in the last frame` : ''}
        </p>
      </Card>

      <ErrorMessage error={liveError} />

      {session.status === 'active' && (
        <div className="camera">
          <video ref={videoRef} playsInline muted aria-label="Classroom camera" />
          <div className="row">
            {live ? (
              <button type="button" onClick={stopStreaming}>
                Pause camera
              </button>
            ) : (
              <button type="button" className="primary" onClick={startStreaming}>
                Start camera
              </button>
            )}
            <button type="button" onClick={() => end.mutate()} disabled={end.isPending}>
              End session
            </button>
            {streaming === 'connecting' && <span className="meta">Connecting…</span>}
            {streaming === 'reconnecting' && <span className="meta">Reconnecting…</span>}
          </div>
          {cameraError && (
            <p role="alert" className="error">
              {cameraError}
            </p>
          )}
          <p className="meta">
            Frames are analysed and discarded. No video or image is stored, and a student is only
            marked present after several confirmations.
          </p>
        </div>
      )}

      {suggestions.length > 0 && (
        <section aria-label="Needs review">
          <SectionLabel>Needs your decision</SectionLabel>
          <p className="meta">
            These looked close but not close enough to mark automatically. Nothing is recorded
            until you decide.
          </p>
          <table className="data">
            <tbody>
              {suggestions.map((suggestion) => (
                <tr key={suggestion.student_id}>
                  <td>
                    {suggestion.name}
                    {suggestion.twin && (
                      <span className="meta">
                        {' '}
                        — or {suggestion.twin.name} ({suggestion.twin.similarity.toFixed(2)}),
                        their confirmed twin: the camera cannot tell them apart. If it is{' '}
                        {suggestion.twin.name}, dismiss this and mark them in the roster.
                      </span>
                    )}
                  </td>
                  <td>{suggestion.similarity.toFixed(2)}</td>
                  <td>
                    seen {suggestion.sightings} time{suggestion.sightings === 1 ? '' : 's'}
                  </td>
                  <td>
                    <button
                      type="button"
                      onClick={() =>
                        decideSuggestion.mutate({
                          studentId: suggestion.student_id,
                          decision: 'confirm',
                        })
                      }
                    >
                      Mark present
                    </button>{' '}
                    <button
                      type="button"
                      onClick={() =>
                        decideSuggestion.mutate({
                          studentId: suggestion.student_id,
                          decision: 'reject',
                        })
                      }
                    >
                      Dismiss
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <SectionLabel>Present ({present.length})</SectionLabel>
      {present.length === 0 ? (
        <p className="meta">Nobody has been recognised yet.</p>
      ) : (
        <table className="data" aria-label="Present">
          <thead>
            <tr>
              <th>Student</th>
              <th>Marked by</th>
              <th>Confidence</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {present.map((record) => (
              <tr key={record.student_id}>
                <td>
                  {record.name} <span className="meta">{record.student_number}</span>
                </td>
                <td>
                  {record.marked_by === 'ai' ? (
                    <StatusPill tone={record.review_status === 'confirmed' ? 'success' : 'warning'}>
                      {record.review_status === 'confirmed' ? 'AI · confirmed' : 'AI · unreviewed'}
                    </StatusPill>
                  ) : (
                    <StatusPill tone="neutral">you</StatusPill>
                  )}
                </td>
                <td>{record.confidence != null ? record.confidence.toFixed(2) : '—'}</td>
                <td>
                  {record.marked_by === 'ai' && record.review_status !== 'confirmed' && (
                    <>
                      <button type="button" onClick={() => confirmMark.mutate(record.student_id)}>
                        Confirm
                      </button>{' '}
                    </>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      override.mutate({ studentId: record.student_id, status: 'absent' })
                    }
                  >
                    Not present
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <SectionLabel>Not seen yet ({notSeen.length})</SectionLabel>
      <p className="meta">
        Not absent — not yet. These become absences only when you finalize the session.
      </p>
      {notSeen.length > 0 && (
        <table className="data" aria-label="Not seen yet">
          <tbody>
            {notSeen.map((student) => (
              <tr key={student.student_id}>
                <td>
                  {student.name} <span className="meta">{student.student_number}</span>
                </td>
                <td>
                  <button
                    type="button"
                    onClick={() =>
                      override.mutate({ studentId: student.student_id, status: 'present' })
                    }
                  >
                    Mark present
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <SectionLabel>Finish</SectionLabel>
      <p className="meta">
        Finalizing records {notSeen.length} absence{notSeen.length === 1 ? '' : 's'} and closes the
        session. This is the point at which absences start to count.
      </p>
      <button
        type="button"
        className="primary"
        onClick={() => finalize.mutate()}
        disabled={finalize.isPending}
      >
        {finalize.isPending ? 'Finalizing…' : 'Finalize attendance'}
      </button>
    </section>
  );
}
