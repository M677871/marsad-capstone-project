import { useState } from 'react';

import { ChartTooltip } from './ChartTooltip.jsx';
import { useChartWidth } from '../hooks/useChartWidth.js';
import { barPath } from '../utils/chart-paths.js';
import { percent } from '../utils/present.js';

const ROW = 30;
export function AbsenceBars({ rows, thresholds }) {
  const [tip, setTip] = useState(null);
  const [ref, width] = useChartWidth(640);
  const sorted = [...rows].sort((a, b) => b.absences - a.absences || a.name.localeCompare(b.name));
  const nameWidth = Math.min(170, Math.round(width * 0.43));
  const nameLimit = Math.floor((nameWidth - 10) / 7);
  const right = 32;
  const top = 8;
  const height = top + sorted.length * ROW + 8;
  const max = Math.max(...sorted.map((r) => r.absences), thresholds?.drop ?? 0, 1);
  const plotW = width - nameWidth - right;
  const x = (value) => nameWidth + (value / max) * plotW;

  const lines = thresholds
    ? [
        { key: 'warning', value: thresholds.warning, label: `warning ${thresholds.warning}` },
        { key: 'drop', value: thresholds.drop, label: `drop ${thresholds.drop}` },
      ]
    : [];

  return (
    <>
      {lines.length > 0 && (
        <ul className="chart-thresholds" aria-label="Absence thresholds">
          {lines.map((line) => <li key={line.key} className={line.key}>{line.label}</li>)}
        </ul>
      )}
      <div className="chart" ref={ref} onMouseLeave={() => setTip(null)}>
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="group"
          aria-label={`Absences per student, ${sorted.length} students with at least one absence`}
        >
          {lines.map((line) => (
            <g key={line.key} className={`chart-threshold ${line.key}`}>
              <line x1={x(line.value)} x2={x(line.value)} y1={top - 6} y2={height - 4} />
            </g>
          ))}
          {sorted.map((row, index) => {
            const rowY = top + index * ROW;
            const barH = 16;
            const barY = rowY + (ROW - barH) / 2;
            const label = `${row.name}: ${row.absences} ${row.absences === 1 ? 'absence' : 'absences'}, attended ${percent(row.attendance_rate)} of ${row.occasions}`;
            const show = () =>
              setTip({
                x: (x(row.absences) / width) * 100,
                y: (barY / height) * 100,
                value: `${row.absences} ${row.absences === 1 ? 'absence' : 'absences'}`,
                lines: [row.name, `attended ${percent(row.attendance_rate)} of ${row.occasions}`],
              });
            return (
              <g key={row.student_id}>
                <text x={nameWidth - 10} y={rowY + ROW / 2 + 4} textAnchor="end" className="chart-name">
                  {row.name.length > nameLimit ? `${row.name.slice(0, nameLimit - 1)}…` : row.name}
                </text>
                <path className="chart-bar" d={barPath(nameWidth, barY, x(row.absences) - nameWidth, barH)} />
                <text x={x(row.absences) + 6} y={rowY + ROW / 2 + 4} className="chart-value">
                  {row.absences}
                </text>
                <rect
                  className="chart-hit"
                  x={0}
                  y={rowY}
                  width={width}
                  height={ROW}
                  tabIndex={0}
                  role="img"
                  aria-label={label}
                  onMouseEnter={show}
                  onFocus={show}
                  onBlur={() => setTip(null)}
                  onClick={show}
                  onKeyDown={(event) => {
                    if (event.key === 'Escape') setTip(null);
                  }}
                />
              </g>
            );
          })}
          <line className="chart-baseline" x1={nameWidth} x2={nameWidth} y1={top - 4} y2={height - 4} />
        </svg>
        <ChartTooltip tip={tip} />
      </div>
    </>
  );
}
