import { useState } from 'react';
import { EmptyState } from '../../../shared/ui/Pieces.jsx';

import { ChartTooltip } from './ChartTooltip.jsx';
import { useChartWidth } from '../hooks/useChartWidth.js';
import { columnPath } from '../utils/chart-paths.js';
import { onlyTime, percent, shortDate } from '../utils/present.js';

const TREND = { height: 240, left: 40, right: 16, top: 22, bottom: 36 };
// A second axis line (the start time) when two sessions share a date.
const TIME_LINE = 14;
// Each column carries its percentage when its slot is at least this wide.
const VALUE_LABEL_BAND = 40;
// A session where nobody was present still shows a sliver, so it never reads as a missing one.
const MIN_COLUMN = 2;

export function SessionTrend({ sessions, average }) {
  const [tip, setTip] = useState(null);
  const [ref, width] = useChartWidth(640);
  if (sessions.length === 0) {
    return <EmptyState compact icon="chart">No finalized sessions yet. A session counts here once it is finalized.</EmptyState>;
  }
  const perDate = sessions.reduce((count, s) => ({ ...count, [s.date]: (count[s.date] ?? 0) + 1 }), {});
  const sharedDates = sessions.some((s) => perDate[s.date] > 1);
  const { left, right, top } = TREND;
  const bottom = TREND.bottom + (sharedDates ? TIME_LINE : 0);
  const height = TREND.height + (sharedDates ? TIME_LINE : 0);
  const plotW = width - left - right;
  const plotH = height - top - bottom;
  const band = plotW / sessions.length;
  const barW = Math.min(24, band * 0.6);
  const y = (rate) => top + plotH * (1 - rate);
  const every = Math.max(1, Math.ceil(sessions.length / Math.max(1, Math.floor(plotW / 70))));
  const showValues = band >= VALUE_LABEL_BAND;
  const lowest = sessions.reduce((min, s) => (s.rate < min.rate ? s : min), sessions[0]);
  const hasAverage = average !== null && average !== undefined;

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
    <>
      {hasAverage && (
        <ul className="chart-thresholds" aria-label="Reference line">
          <li className="average">average {percent(average)}</li>
        </ul>
      )}
      <div className="chart" ref={ref} onMouseLeave={() => setTip(null)}>
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="group"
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
          {hasAverage && (
            <g className="chart-reference">
              <line x1={left} x2={width - right} y1={y(average)} y2={y(average)} />
            </g>
          )}
          {sessions.map((session, index) => {
            const cx = left + band * index + band / 2;
            const columnH = Math.max(plotH * session.rate, MIN_COLUMN);
            const labelX = Math.min(cx, width - 26);
            const label = `${shortDate(session.date)}, ${onlyTime(session.start)}: ${percent(session.rate)} present, ${session.present} present and ${session.absent} absent`;
            return (
              <g key={session.id}>
                <path
                  className={`chart-col${tip && tip.index === index ? ' active' : ''}`}
                  d={columnPath(cx - barW / 2, top + plotH - columnH, barW, columnH)}
                />
                {showValues && (
                  <text x={cx} y={top + plotH - columnH - 6} textAnchor="middle" className="chart-value" aria-hidden="true">
                    {percent(session.rate)}
                  </text>
                )}
                <rect
                  className="chart-hit"
                  x={left + band * index}
                  y={top}
                  width={band}
                  height={plotH}
                  tabIndex={0}
                  role="img"
                  aria-label={label}
                  onMouseEnter={() => show(session, index)}
                  onFocus={() => show(session, index)}
                  onBlur={() => setTip(null)}
                  onClick={() => show(session, index)}
                  onKeyDown={(event) => {
                    if (event.key === 'Escape') setTip(null);
                  }}
                />
                {index % every === 0 && (
                  <text x={labelX} y={top + plotH + 18} textAnchor="middle" className="chart-tick">
                    <tspan x={labelX}>{shortDate(session.date)}</tspan>
                    {perDate[session.date] > 1 && (
                      <tspan x={labelX} dy={TIME_LINE}>{onlyTime(session.start)}</tspan>
                    )}
                  </text>
                )}
              </g>
            );
          })}
          <line className="chart-baseline" x1={left} x2={width - right} y1={top + plotH} y2={top + plotH} />
        </svg>
        <ChartTooltip tip={tip} />
      </div>
    </>
  );
}
