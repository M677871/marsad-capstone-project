import { StatusBadge } from './Pieces.jsx';

// A reviewed flag keeps its outcome in words: confirmed stays red, a dismissed one goes grey.
export function Decision({ event, onDecide, pending }) {
  if (event.review_status !== 'unreviewed') {
    const confirmed = event.review_status === 'confirmed';
    return (
      <StatusBadge
        severity={confirmed ? 'critical' : 'neutral'}
        icon={confirmed ? 'critical' : false}
        className="review-status"
      >
        {event.review_status}
      </StatusBadge>
    );
  }
  return (
    <span className="clip-decision">
      <button type="button" disabled={pending} onClick={() => onDecide('confirmed')}>
        Confirm
      </button>{' '}
      <button type="button" disabled={pending} onClick={() => onDecide('dismissed')}>
        Dismiss
      </button>
    </span>
  );
}
