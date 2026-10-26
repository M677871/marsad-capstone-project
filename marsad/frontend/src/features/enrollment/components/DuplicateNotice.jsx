import { useState } from 'react';

import { StatusPill } from '../../../shared/components/Pieces.jsx';

const DUPLICATE_TITLES = {
  same_photo: 'This photo is already enrolled for another student',
  likely_same_person: 'These photos look like a student who is already enrolled',
  possible_match: 'These photos look a little like a student who is already enrolled',
};

/**
 * The API refused an enrollment because the face is close to another student's (409
 * duplicate_face / possible_duplicate_face). It says who, when the director may see that student,
 * and offers only what that tier allows:
 *
 * - the same photo: use a different photo — nothing else;
 * - likely the same person: use a different photo, or confirm they are different people (twins,
 *   say) with a written reason, which is recorded;
 * - a possible match: confirm this is a different person, or cancel.
 *
 * It is a question for a human, not a verdict: nothing here decides who anybody is.
 */
export function DuplicateNotice({
  error,
  pending,
  onUseDifferentPhoto,
  onCancel,
  onConfirmPossibleMatch,
  onConfirmDistinct,
}) {
  const details = error.details ?? {};
  const matches = details.matches ?? [];
  const [distinct, setDistinct] = useState(false);
  const [reason, setReason] = useState('');
  const likely = matches.filter((match) => match.tier === 'likely_same_person');

  return (
    <div className="card duplicate-notice" role="alert">
      <StatusPill tone={details.tier === 'possible_match' ? 'warning' : 'danger'}>
        {DUPLICATE_TITLES[details.tier] ?? 'This face is already enrolled'}
      </StatusPill>
      <p>{error.message}</p>
      {matches.length > 0 && (
        <ul className="duplicate-matches">
          {matches.map((match) => (
            <li key={match.student_id}>
              <strong>{match.name}</strong> ({match.student_number}) —{' '}
              {match.same_file
                ? 'the very same photo file'
                : `similarity ${match.similarity.toFixed(2)}`}
            </li>
          ))}
        </ul>
      )}
      {details.hidden_matches > 0 && matches.length === 0 && (
        <p className="meta">The student it matched is not one you can see, so they are not named.</p>
      )}

      {distinct ? (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            onConfirmDistinct(
              likely.map((match) => match.student_id),
              reason.trim(),
            );
          }}
        >
          <label>
            Why are they different people? (for example: identical twins, checked against both ID
            cards)
            <textarea
              value={reason}
              required
              maxLength={500}
              rows={3}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
          <p className="meta">Your name and this reason are recorded with the enrollment.</p>
          <div className="row">
            <button type="submit" className="primary" disabled={!reason.trim() || pending}>
              {pending ? 'Enrolling…' : 'Confirm and enroll'}
            </button>
            <button type="button" onClick={() => setDistinct(false)}>
              Back
            </button>
          </div>
        </form>
      ) : (
        <div className="row">
          {details.can_confirm_possible_match && (
            <button
              type="button"
              className="primary"
              onClick={onConfirmPossibleMatch}
              disabled={pending}
            >
              {pending ? 'Enrolling…' : 'This is a different person — enroll'}
            </button>
          )}
          {details.can_confirm_distinct && (
            <button type="button" onClick={() => setDistinct(true)}>
              These are different people (e.g. twins)
            </button>
          )}
          {details.tier === 'possible_match' ? (
            <button type="button" onClick={onCancel}>
              Cancel
            </button>
          ) : (
            <button type="button" onClick={onUseDifferentPhoto}>
              Use a different photo
            </button>
          )}
        </div>
      )}
    </div>
  );
}
