import { percent } from '../utils/present.js';
import { STANDING } from '../utils/standing.js';
import { EmptyState } from '../../../shared/ui/Pieces.jsx';

export function StandingBar({ students, atWarning, atDrop }) {
  const counts = {
    ok: Math.max(0, students - atWarning),
    warning: Math.max(0, atWarning - atDrop),
    drop: atDrop,
  };
  if (students === 0) return <EmptyState compact icon="inbox">No students enrolled yet.</EmptyState>;
  return (
    <figure className="standing" aria-label="Students by absence standing">
      <div className="standing-bar" aria-hidden="true">
        {STANDING.filter((s) => counts[s.key] > 0).map((s) => (
          <span
            key={s.key}
            className={`standing-seg ${s.className}`}
            style={{ flexGrow: counts[s.key] }}
            title={`${s.label}: ${counts[s.key]}`}
          />
        ))}
      </div>
      <ul className="chart-legend">
        {STANDING.map((s) => (
          <li key={s.key}>
            <span className={`swatch ${s.className}`} aria-hidden="true" />
            <span className="legend-label">{s.label}</span>
            <strong>{counts[s.key]}</strong>
            <span className="meta">{percent(counts[s.key] / students)}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
