import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useState } from 'react';

import { openEventStream } from '../../../shared/api/ws.js';
import { useAuth } from '../../../shared/auth/context.js';
import {
  AlertCard,
  Card,
  EmptyState,
  ErrorMessage,
  Loading,
  SectionLabel,
  StatusBadge,
  StatusPill,
  ScrollRegion,
} from '../../../shared/ui/Pieces.jsx';
import FlagRow from './FlagRow.jsx';
import { useFlagIncident } from '../services/clips.service.js';
import { useCameraStream } from '../../../shared/hooks/useCameraStream.js';
import {
  EXAMS_AWAITING_REVIEW_KEY,
  EXAMS_KEY,
  closeGraceWindow,
  endExam,
  examKey,
  reviewEvent,
  useExam,
} from '../services/proctoring.service.js';
import { time } from '../utils/proctoring-format.js';
import { PairedCameras } from './PairedCameras.jsx';

// What the alert at the top says. It describes what was seen, never a judgement about it.
const ALERT_LABEL = {
  face_not_visible: 'Face not visible',
  multiple_persons: 'More than one person',
  phone_detected: 'Phone detected',
  instructor_flag: 'Flagged by an instructor',
};

const ackKey = (examId) => `mrsad.proctoring.acknowledged.${examId}`;

function readAcknowledged(examId) {
  try {
    return new Set(JSON.parse(sessionStorage.getItem(ackKey(examId)) ?? '[]'));
  } catch {
    return new Set();
  }
}

const EVENT_LABEL = {
  face_not_visible: 'Face not visible',
  multiple_persons: 'More than one person',
  phone_detected: 'Phone',
  instructor_flag: 'Flagged by an instructor',
};

export function LiveExam({ examId, onClosed }) {
  const { request, token } = useAuth();
  const queryClient = useQueryClient();
  const [error, setError] = useState(null);
  const [lastAck, setLastAck] = useState(null);
  // Acknowledging an alert only hides its card in this tab; the flag stays unreviewed until an
  // instructor confirms or dismisses it.
  const [acknowledged, setAcknowledged] = useState(() => readAcknowledged(examId));
  const acknowledge = (eventId) =>
    setAcknowledged((current) => {
      const next = new Set(current).add(eventId);
      try {
        sessionStorage.setItem(ackKey(examId), JSON.stringify([...next]));
      } catch {
        // Storage refused (a private window): the card stays hidden until the page reloads.
      }
      return next;
    });

  const state = useExam(examId);

  const refresh = useCallback(
    () => queryClient.invalidateQueries({ queryKey: examKey(examId) }),
    [queryClient, examId],
  );

  useEffect(() => {
    if (!token) return undefined;
    return openEventStream({
      token,
      onEvent: (event) => {
        if (event.exam_id === examId) refresh();
      },
      onStatus: (status, message) => {
        if (status === 'error') setError(new Error(message));
      },
    });
  }, [token, examId, refresh]);

  const { videoRef, cameraError, streaming, startStreaming, stopStreaming } = useCameraStream({
    connection: { token, sessionId: examId, sessionKind: 'exam' },
    onAck: (ack) => {
      setLastAck(ack);
      if (ack.arrived?.length || ack.events_opened) refresh();
    },
    onError: setError,
  });

  const closeGrace = useMutation({
    mutationFn: () => closeGraceWindow(request, examId),
    onSuccess: refresh,
    onError: setError,
  });

  const end = useMutation({
    mutationFn: () => endExam(request, examId),
    onSuccess: () => {
      stopStreaming();
      queryClient.invalidateQueries({ queryKey: EXAMS_KEY });
      refresh();
    },
    onError: setError,
  });

  const review = useMutation({
    mutationFn: ({ eventId, decision }) => reviewEvent(request, examId, eventId, decision),
    onSuccess: () => {
      refresh();
      queryClient.invalidateQueries({ queryKey: EXAMS_AWAITING_REVIEW_KEY });
    },
    onError: setError,
  });

  const flag = useFlagIncident(examId);
  const [flagged, setFlagged] = useState(null);
  const raiseFlag = (target, what) =>
    flag.mutate(target, {
      onSuccess: () => {
        setError(null);
        setFlagged(`Flagged ${what}. Its clip appears under Flagged for review once recorded.`);
      },
      onError: (cause) => {
        setFlagged(null);
        setError(cause);
      },
    });

  if (state.isLoading) return <Loading shape="table">Loading the exam…</Loading>;
  if (state.error) return <ErrorMessage error={state.error} />;

  const { exam, students, events } = state.data;
  const arriving = exam.status === 'pre_attendance';
  const live = streaming === 'streaming';
  const unreviewed = events.filter((event) => event.review_status === 'unreviewed');
  const alerts = unreviewed
    .filter((event) => !acknowledged.has(event.id))
    .sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));
  const flaggedStudents = new Set(unreviewed.map((event) => event.student_id).filter(Boolean));
  const feeds = state.data.camera_feeds ?? [];
  const seated = new Set(state.data.seated_student_ids ?? []);
  const running = exam.status !== 'ended';

  return (
    <section aria-label="Exam" className="live-view">
      <Card>
        <StatusPill
          tone={arriving ? 'warning' : exam.status === 'ended' ? 'neutral' : 'success'}
        >
          {arriving ? 'Students arriving' : exam.status === 'ended' ? 'Ended' : 'Monitoring'}
        </StatusPill>
        <h3>{exam.courses.map((c) => c.course_code).join(' + ')}</h3>
        <p className="meta">
          {arriving
            ? `${exam.present_count} of ${exam.roster_count} recognised · register settles at ${time(exam.grace_closes_at)}`
            : `${exam.present_count} present · ${exam.absent_count} absent · ${exam.roster_count} on the roster`}
          {lastAck ? ` · ${lastAck.people ?? 0} people in the last frame` : ''}
        </p>
        <button type="button" onClick={onClosed}>
          Back
        </button>
      </Card>

      <ErrorMessage error={error} />

      <div className="alert-stack" aria-live="assertive" aria-label="New flags">
        {alerts.map((event) => (
          <AlertCard
            key={event.id}
            severity="critical"
            title={
              <>
                <strong>{event.student_name ?? 'Student not identified'}</strong>
                {' — '}
                {ALERT_LABEL[event.event_type] ?? event.event_type}
              </>
            }
            actions={
              <>
                <a className="button" href={`#flag-${event.id}`}>
                  Review
                </a>
                <button type="button" onClick={() => acknowledge(event.id)}>
                  Acknowledge
                </button>
              </>
            }
          >
            <span>{time(event.timestamp)}</span>
            {event.confidence != null && <span>confidence {event.confidence.toFixed(2)}</span>}
            <span>flagged for review</span>
          </AlertCard>
        ))}
      </div>

      {exam.status !== 'ended' && (
        <div className="camera">
          <video ref={videoRef} playsInline muted aria-label="Exam room camera" />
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
            {arriving && (
              <button
                type="button"
                onClick={() => closeGrace.mutate()}
                disabled={closeGrace.isPending}
              >
                Settle the register now
              </button>
            )}
            <button type="button" onClick={() => end.mutate()} disabled={end.isPending}>
              End exam
            </button>
            {streaming === 'connecting' && <span className="meta">Connecting…</span>}
          </div>
          {cameraError && (
            <p role="alert" className="error">
              {cameraError}
            </p>
          )}
          <p className="meta">
            Frames are analysed and discarded, except a short clip around each flag, which is kept
            for you to review and deleted on a schedule. Nothing here is a judgement — each flag is
            for you to confirm or dismiss.
          </p>
          {feeds.length > 0 && (
            <div className="flag-feeds" role="group" aria-label="Flag incident on a camera">
              <span className="meta">Something the cameras cannot judge for themselves?</span>
              {feeds.map((feed) => (
                <button
                  key={feed.camera_id}
                  type="button"
                  disabled={flag.isPending}
                  onClick={() => raiseFlag({ camera_id: feed.camera_id }, feed.label)}
                >
                  Flag incident — {feed.label}
                </button>
              ))}
            </div>
          )}
          {flagged && (
            <p className="success" role="status">
              {flagged}
            </p>
          )}
        </div>
      )}

      {exam.status !== 'ended' && <PairedCameras examId={examId} />}

      <div className="label-row">
        <SectionLabel>Flagged for review ({unreviewed.length})</SectionLabel>
        {events.length > 0 && unreviewed.length === 0 && (
          <StatusBadge severity="success" icon="success">
            All reviewed
          </StatusBadge>
        )}
      </div>
      {events.length === 0 ? (
        <EmptyState compact icon="success" title="Nothing has been flagged." />
      ) : (
        <ScrollRegion label="Proctoring events">
          <table className="data" aria-label="Proctoring events">
            <thead>
              <tr>
                <th>Time</th>
                <th>Student</th>
                <th>What was seen</th>
                <th>Confidence</th>
                <th>Clip</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <FlagRow
                  key={event.id}
                  examId={examId}
                  event={event}
                  pending={review.isPending}
                  onDecide={(decision) => review.mutate({ eventId: event.id, decision })}
                  cells={[
                    <td key="time">{time(event.timestamp)}</td>,
                    <td key="student">{event.student_name ?? <em>not identified</em>}</td>,
                    <td key="what">{EVENT_LABEL[event.event_type] ?? event.event_type}</td>,
                    <td key="confidence">
                      {event.confidence != null ? event.confidence.toFixed(2) : '—'}
                    </td>,
                  ]}
                />
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}

      <SectionLabel>{arriving ? 'Arrived' : 'Register'}</SectionLabel>
      {arriving && (
        <p className="meta">
          Nobody is absent yet — anyone not recognised when the grace window closes will be.
        </p>
      )}
      <ScrollRegion label="Exam register">
        <table className="data" aria-label="Exam register">
          <tbody>
            {students.map((student) => (
              <tr
                key={student.student_id}
                className={flaggedStudents.has(student.student_id) ? 'row-flagged' : undefined}
              >
                <td>
                  {flaggedStudents.has(student.student_id) && (
                    <span className="pulse-dot" aria-hidden="true" />
                  )}
                  {student.name} <span className="meta">{student.student_number}</span>
                  {flaggedStudents.has(student.student_id) && (
                    <>
                      {' '}
                      <StatusBadge severity="critical">Flagged for review</StatusBadge>
                    </>
                  )}
                </td>
                <td className="meta">{student.course.course_code}</td>
                <td>
                  {student.status === 'present' && <StatusPill tone="success">present</StatusPill>}
                  {student.status === 'absent' && <StatusPill tone="danger">absent</StatusPill>}
                  {student.status === 'pending' &&
                    (student.first_detected_at ? (
                      <StatusPill tone="success">seen {time(student.first_detected_at)}</StatusPill>
                    ) : (
                      <StatusPill tone="neutral">not yet seen</StatusPill>
                    ))}
                </td>
                <td>
                  {running && seated.has(student.student_id) && (
                    <button
                      type="button"
                      aria-label={`Flag incident: ${student.name}`}
                      disabled={flag.isPending}
                      onClick={() =>
                        raiseFlag({ student_id: student.student_id }, `${student.name}'s seat`)
                      }
                    >
                      Flag incident
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
    </section>
  );
}
