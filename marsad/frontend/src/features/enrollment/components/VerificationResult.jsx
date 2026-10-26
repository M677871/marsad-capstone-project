import { StatusPill } from '../../../shared/components/Pieces.jsx';

export function VerificationResult({ verification, student }) {
  const { outcome, is_expected_student: expected, best, runner_up: runnerUp } = verification;
  const tone =
    outcome === 'accept' && expected ? 'success' : outcome === 'reject' ? 'danger' : 'warning';
  return (
    <div className="card" role="status">
      <StatusPill tone={tone}>
        {outcome === 'accept' && expected && 'Recognised'}
        {outcome === 'accept' && !expected && 'Matched the wrong student'}
        {outcome === 'review' && 'Too uncertain to mark automatically'}
        {outcome === 'reject' && 'Not recognised'}
      </StatusPill>
      {best ? (
        <p>
          Closest: <strong>{best.name}</strong> at {best.similarity.toFixed(3)}
          {runnerUp ? `, then ${runnerUp.name} at ${runnerUp.similarity.toFixed(3)}` : ''}.
        </p>
      ) : (
        <p>No enrolled student was close enough to consider.</p>
      )}
      {!expected && best && (
        <p className="error">
          This capture is closer to {best.name} than to {student.name}. Re-enroll before using it
          for attendance.
        </p>
      )}
    </div>
  );
}
