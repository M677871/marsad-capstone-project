import { ErrorMessage, ScrollRegion, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { usePendingFinalization } from '../services/attendance.service.js';

export function PendingFinalization({ onOpen, openId }) {
  const pending = usePendingFinalization();

  if (pending.error) return <ErrorMessage error={pending.error} />;
  const waiting = (pending.data ?? []).filter((item) => item.id !== openId);
  if (waiting.length === 0) return null;

  return (
    <section aria-label="Waiting to be finalized">
      <SectionLabel>Waiting to be finalized</SectionLabel>
      <p className="meta">
        These sessions have ended. Their absences are not recorded until you review and finalize
        them.
      </p>
      <ScrollRegion label="Sessions awaiting finalization">
        <table className="data pending-list">
          <tbody>
            {waiting.map((item) => (
              <tr key={item.id}>
                <th scope="row">
                  {item.course.course_code} <span className="meta">{item.session_date}</span>
                </th>
                <td>
                  {item.present_count} of {item.roster_count} seen
                </td>
                <td>
                  <button type="button" onClick={() => onOpen(item.id)}>
                    Review and finalize
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
    </section>
  );
}
