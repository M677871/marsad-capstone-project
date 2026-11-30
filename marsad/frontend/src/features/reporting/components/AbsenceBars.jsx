import { useState } from 'react';

import { ChartTooltip } from './ChartTooltip.jsx';
import { useChartWidth } from '../hooks/useChartWidth.js';
import { barPath } from '../utils/chart-paths.js';
import { percent } from '../utils/present.js';
import { STANDING, standingOf } from '../utils/standing.js';

const ROW = 30;
const absencesText = (n) => `${n} ${n === 1 ? 'absence' : 'absences'}`;

// One bar per student, coloured by where they stand against the thresholds, with the same three
// colours and labels as the absence standing card. Colour is never the only signal: the key names
// each colour, each bar crosses the dashed threshold lines it has passed, its tooltip and label say
// the standing in words, and the table view has a standing column.
export function AbsenceBars({ rows, thresholds }) {
  const [tip, setTip] = useState(null);
  const [ref, width] = useChartWidth(640);
  const sorted = [...rows].sort((a, b) => b.absences - a.absences || a.name.localeCompare(b.name));
  const nameWidth = Math.min(170, Math.round(width * 0.43));
  const top = 8;
  const height = top + sorted.length * ROW + 8;
  const max = Math.max(...sorted.map((r) => r.absences), thresholds?.drop ?? 0, 1);
  const right = Math.max(32, String(max).length * 8 + 10);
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
        <div className="chart-key">
          <ul className="chart-key-list" aria-label="Bar colours: absence standing">
            {STANDING.map((band) => (
              <li key={band.key}>
                <span className={`swatch ${band.className}`} aria-hidden="true" />
                {band.label}
              </li>
            ))}
          </ul>
          <ul className="chart-thresholds" aria-label="Absence thresholds">
            {lines.map((line) => <li key={line.key} className={line.key}>{line.label}</li>)}
          </ul>
        </div>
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
            const standing = standingOf(row.absences, thresholds);
            const attended = `attended ${percent(row.attendance_rate)} of ${row.occasions}`;
            const words = [absencesText(row.absences), standing?.label.toLowerCase(), attended].filter(Boolean);
            const label = `${row.name}: ${words.join(', ')}`;
            const show = () =>
              setTip({
                x: (x(row.absences) / width) * 100,
                y: (barY / height) * 100,
                value: absencesText(row.absences),
                lines: [row.name, ...(standing ? [standing.label] : []), attended],
              });
            return (
              <g key={row.student_id}>
                <foreignObject x={0} y={rowY} width={nameWidth - 10} height={ROW} aria-hidden="true">
                  <div className="chart-name" style={{ lineHeight: `${ROW}px` }}>{row.name}</div>
                </foreignObject>
                <path
                  className={`chart-bar${standing ? ` ${standing.className}` : ''}`}
                  d={barPath(nameWidth, barY, x(row.absences) - nameWidth, barH)}
                />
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
