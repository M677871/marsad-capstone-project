import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { onlyTime } from '../utils/present.js';
import { SessionTrend } from './SessionTrend.jsx';

const session = (id, date, start, present, absent) => ({
  id,
  date,
  start,
  present,
  absent,
  rate: present / (present + absent),
});

const SESSIONS = [
  session('a', '2026-09-18', '2026-09-18T05:00:00Z', 3, 2),
  session('b', '2026-09-18', '2026-09-18T09:00:00Z', 1, 3),
  session('c', '2026-10-10', '2026-10-10T05:00:00Z', 0, 6),
  session('d', '2026-11-05', '2026-11-05T05:00:00Z', 1, 5),
];

describe('attendance per session chart', () => {
  it('prints each session’s share and still draws a session nobody attended', () => {
    const { container } = render(<SessionTrend sessions={SESSIONS} average={0.29} />);
    const values = [...container.querySelectorAll('text.chart-value')].map((text) => text.textContent);
    expect(values).toEqual(['60%', '25%', '0%', '17%']);
    for (const column of container.querySelectorAll('path.chart-col')) expect(column.getAttribute('d')).not.toBe('');
  });

  it('tells two sessions on the same day apart by their start time', () => {
    const { container } = render(<SessionTrend sessions={SESSIONS} average={0.29} />);
    const ticks = [...container.querySelectorAll('text.chart-tick')].filter((text) => text.querySelector('tspan'));
    const lines = ticks.map((text) => [...text.querySelectorAll('tspan')].map((tspan) => tspan.textContent));
    expect(lines[0]).toEqual([expect.any(String), onlyTime(SESSIONS[0].start)]);
    expect(lines[1]).toEqual([expect.any(String), onlyTime(SESSIONS[1].start)]);
    expect(lines[2]).toHaveLength(1);
  });

  it('names the dashed average line in the key above the chart', () => {
    render(<SessionTrend sessions={SESSIONS} average={0.29} />);
    const key = screen.getByRole('list', { name: 'Reference line' });
    expect(within(key).getByRole('listitem')).toHaveTextContent('average 29%');
  });
});
