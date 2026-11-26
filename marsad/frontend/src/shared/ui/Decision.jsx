import { StatusPill } from './Pieces.jsx';

export function Decision({ event, onDecide, pending }) {
  if (event.review_status !== 'unreviewed') {
    return (
      <StatusPill tone={event.review_status === 'confirmed' ? 'danger' : 'neutral'}>
        {event.review_status}
      </StatusPill>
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
