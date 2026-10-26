import { SectionLabel } from '../../../shared/components/Pieces.jsx';
import { usePendingFinalization } from '../services/attendance.service.js';

/**
 * Sessions that have ended but nobody has finalized (spec §4.11 D).
 *
 * They leave the dashboard the moment they end, so this is the only place they are visible —
 * and until one is finalized, its absences do not exist.
 */
export function PendingFinalization({ onOpen, openId }) {
  const pending = usePendingFinalization();

  const waiting = (pending.data ?? []).filter((item) => item.id !== openId);
  if (waiting.length === 0) return null;

  return (
    <section aria-label="Waiting to be finalized">
      <SectionLabel>Waiting to be finalized</SectionLabel>
      <p className="meta">
        These sessions have ended. Their absences are not recorded until you review and finalize
        them.
      </p>
      <table className="data">
        <tbody>
          {waiting.map((item) => (
            <tr key={item.id}>
              <td>
                {item.course.course_code} <span className="meta">{item.session_date}</span>
              </td>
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
    </section>
  );
}
