import { useAuth } from '../../../shared/auth/context.js';
import { StatusPill } from '../../../shared/components/Pieces.jsx';
import { ReportClip } from '../../proctoring/components/ReportClip.jsx';
import { useReviewFlag } from '../../proctoring/services/clips.service.js';
import { REVIEW_LABEL, eventConfidence, eventLabel, when } from '../utils/present.js';

/**
 * Each flag of one exam: what was seen, when, how confident the model was, its review — and its
 * evidence clip, opened on demand, with Confirm and Dismiss beside the video for those who decide.
 */
export function EventTable({ label, events, examId }) {
  const { me } = useAuth();
  const review = useReviewFlag(examId);
  const canDecide = me?.role === 'instructor' || me?.role === 'director';
  return (
    <table aria-label={label} className="dt-table">
      <thead>
        <tr>
          <th scope="col">What was seen</th>
          <th scope="col">When</th>
          <th scope="col">Confidence</th>
          <th scope="col">Camera</th>
          <th scope="col">Review</th>
          <th scope="col">Clip</th>
        </tr>
      </thead>
      <tbody>
        {events.map((event) => (
          <tr key={event.id}>
            <td>{eventLabel(event.event_type)}</td>
            <td>{when(event.timestamp)}</td>
            <td>{eventConfidence(event)}</td>
            <td>{event.camera_label ?? event.camera_id}</td>
            <td>
              <StatusPill tone={event.review_status === 'unreviewed' ? 'neutral' : 'success'}>
                {REVIEW_LABEL[event.review_status] ?? event.review_status}
              </StatusPill>
              {event.reviewed_by_name && <span className="meta"> by {event.reviewed_by_name}</span>}
            </td>
            <td>
              {examId && (
                <ReportClip
                  examId={examId}
                  event={event}
                  canDecide={canDecide}
                  pending={review.isPending}
                  onDecide={(decision) => review.mutate({ eventId: event.id, decision })}
                />
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
