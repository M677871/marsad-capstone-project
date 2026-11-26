import { useState } from 'react';

import { ChartTooltip } from './ChartTooltip.jsx';
import { useChartWidth } from '../hooks/useChartWidth.js';
import { barPath } from '../utils/chart-paths.js';
import { percent } from '../utils/present.js';

// Hand-rolled SVG chart: no chart library, colours from reports.css tokens, every value also
// reachable without hovering (direct labels, the legend, or a table view).

const ROW = 30;
const NAME_W = 170;

const shortName = (name) => (name.length > 24 ? `${name.slice(0, 23)}…` : name);

export function AbsenceBars({ rows, thresholds }) {
  const [tip, setTip] = useState(null);
  const [ref, width] = useChartWidth(640);
  const sorted = [...rows].sort((a, b) => b.absences - a.absences || a.name.localeCompare(b.name));
  const right = 36;
  const top = 26;
  const height = top + sorted.length * ROW + 8;
  const max = Math.max(...sorted.map((r) => r.absences), thresholds?.drop ?? 0, 1);
  const plotW = width - NAME_W - right;
  const x = (value) => NAME_W + (value / max) * plotW;

  const lines = thresholds
    ? [
        { key: 'warning', value: thresholds.warning, label: `warning ${thresholds.warning}` },
        { key: 'drop', value: thresholds.drop, label: `drop ${thresholds.drop}` },
      ]
    : [];

  return (
    <div className="chart" ref={ref} onMouseLeave={() => setTip(null)}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Absences per student, ${sorted.length} students with at least one absence`}
      >
        {lines.map((line) => (
          <g key={line.key} className={`chart-threshold ${line.key}`}>
            <line x1={x(line.value)} x2={x(line.value)} y1={top - 6} y2={height - 4} />
            <text x={x(line.value)} y={top - 10} textAnchor="middle">
              {line.label}
            </text>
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
              <text x={NAME_W - 10} y={rowY + ROW / 2 + 4} textAnchor="end" className="chart-name">
                {shortName(row.name)}
              </text>
              <path className="chart-bar" d={barPath(NAME_W, barY, x(row.absences) - NAME_W, barH)} />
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
                aria-label={label}
                onMouseEnter={show}
                onFocus={show}
                onBlur={() => setTip(null)}
              />
            </g>
          );
        })}
        <line className="chart-baseline" x1={NAME_W} x2={NAME_W} y1={top - 4} y2={height - 4} />
      </svg>
      <ChartTooltip tip={tip} />
    </div>
  );
}
