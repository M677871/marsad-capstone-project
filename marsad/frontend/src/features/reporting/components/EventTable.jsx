import { useAuth } from '../../../shared/auth/context.js';
import { StatusPill, ScrollRegion } from '../../../shared/ui/Pieces.jsx';
import { ReportClip } from './ReportClip.jsx';
import { useReviewFlag } from '../services/clips.service.js';
import { REVIEW_LABEL, eventConfidence, eventLabel, when } from '../utils/present.js';

export function EventTable({ label, events, examId }) {
  const { me } = useAuth();
  const review = useReviewFlag(examId);
  const canDecide = me?.role === 'instructor' || me?.role === 'director';
  return (
    <ScrollRegion label={label} className="dt-scroll">
      <table aria-label={label} className="dt-table">
        <thead>
          <tr>
            <th scope="col">What was seen</th>
            <th scope="col">When</th>
            <th scope="col" className="dt-number">Confidence</th>
            <th scope="col">Camera</th>
            <th scope="col">Review</th>
            <th scope="col">Clip</th>
          </tr>
        </thead>
        <tbody>
          {events.map((event) => (
            <tr key={event.id}>
              <td><div className="dt-text">{eventLabel(event.event_type)}</div></td>
              <td>{when(event.timestamp)}</td>
              <td className="dt-number">{eventConfidence(event)}</td>
              <td><div className="dt-text">{event.camera_label ?? event.camera_id}</div></td>
              <td>
                <StatusPill tone={event.review_status === 'unreviewed' ? 'neutral' : 'success'}>
                  {REVIEW_LABEL[event.review_status] ?? event.review_status}
                </StatusPill>
                {event.reviewed_by_name && <div className="meta dt-text">by {event.reviewed_by_name}</div>}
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
    </ScrollRegion>
  );
}
