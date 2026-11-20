import { useState } from 'react';

import { ChartTooltip } from './ChartTooltip.jsx';
import { useChartWidth } from '../hooks/useChartWidth.js';
import { columnPath } from '../utils/chart-paths.js';
import { onlyTime, percent, shortDate } from '../utils/present.js';

// Hand-rolled SVG chart: no chart library, colours from reports.css tokens, every value also
// reachable without hovering (direct labels, the legend, or a table view).

const TREND = { height: 240, left: 40, right: 16, top: 22, bottom: 36 };

export function SessionTrend({ sessions, average }) {
  const [tip, setTip] = useState(null);
  const [ref, width] = useChartWidth(640);
  if (sessions.length === 0) {
    return <p className="meta">No finalized sessions yet. A session counts here once it is finalized.</p>;
  }
  const { height, left, right, top, bottom } = TREND;
  const plotW = width - left - right;
  const plotH = height - top - bottom;
  const band = plotW / sessions.length;
  const barW = Math.min(24, band * 0.6);
  const y = (rate) => top + plotH * (1 - rate);
  // One date label per ~70px, so they never collide however many sessions there are.
  const every = Math.max(1, Math.ceil(sessions.length / Math.max(1, Math.floor(plotW / 70))));
  const lowest = sessions.reduce((min, s) => (s.rate < min.rate ? s : min), sessions[0]);

  const show = (session, index) =>
    setTip({
      index,
      x: ((left + band * index + band / 2) / width) * 100,
      y: (y(session.rate) / height) * 100,
      value: percent(session.rate),
      lines: [
        `${shortDate(session.date)}, ${onlyTime(session.start)}`,
        `${session.present} present · ${session.absent} absent`,
      ],
    });

  return (
    <div className="chart" ref={ref} onMouseLeave={() => setTip(null)}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Attendance per session: ${sessions.length} finalized sessions, average ${percent(average)}, lowest ${percent(lowest.rate)} on ${shortDate(lowest.date)}`}
      >
        <g className="chart-grid">
          {[0, 0.25, 0.5, 0.75, 1].map((tick) => (
            <g key={tick}>
              <line x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} />
              <text x={left - 8} y={y(tick) + 4} textAnchor="end" className="chart-tick">
                {Math.round(tick * 100)}%
              </text>
            </g>
          ))}
        </g>
        {sessions.map((session, index) => {
          const cx = left + band * index + band / 2;
          const label = `${shortDate(session.date)}, ${onlyTime(session.start)}: ${percent(session.rate)} present, ${session.present} present and ${session.absent} absent`;
          return (
            <g key={session.id}>
              <path
                className={`chart-col${tip && tip.index === index ? ' active' : ''}`}
                d={columnPath(cx - barW / 2, y(session.rate), barW, plotH * session.rate)}
              />
              {/* The hit area is the whole column slot, so a low or empty session is still easy to point at. */}
              <rect
                className="chart-hit"
                x={left + band * index}
                y={top}
                width={band}
                height={plotH}
                tabIndex={0}
                aria-label={label}
                onMouseEnter={() => show(session, index)}
                onFocus={() => show(session, index)}
                onBlur={() => setTip(null)}
              />
              {index % every === 0 && (
                <text x={cx} y={height - bottom + 18} textAnchor="middle" className="chart-tick">
                  {shortDate(session.date)}
                </text>
              )}
            </g>
          );
        })}
        {average !== null && average !== undefined && (
          <g className="chart-reference">
            <line x1={left} x2={width - right} y1={y(average)} y2={y(average)} />
            <text x={width - right} y={y(average) - 6} textAnchor="end">
              average {percent(average)}
            </text>
          </g>
        )}
        <line className="chart-baseline" x1={left} x2={width - right} y1={top + plotH} y2={top + plotH} />
      </svg>
      <ChartTooltip tip={tip} />
    </div>
  );
}
