import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { AbsenceBars } from './AbsenceBars.jsx';

const row = (id, name, absences) => ({
  student_id: id,
  name,
  student_number: id.toUpperCase(),
  absences,
  occasions: 10,
  attendance_rate: (10 - absences) / 10,
});

const ROWS = [row('s1', 'Below Only', 2), row('s2', 'At Drop', 6), row('s3', 'At Warning', 3), row('s4', 'Far Past', 9)];
const THRESHOLDS = { warning: 3, drop: 6 };

describe('absences this semester chart', () => {
  it('colours each bar by where the student stands, like the absence standing card', () => {
    const { container } = render(<AbsenceBars rows={ROWS} thresholds={THRESHOLDS} />);
    const bars = [...container.querySelectorAll('path.chart-bar')].map((bar) => bar.getAttribute('class'));
    // Most absences first: 9 and 6 are at or above drop, 3 is at warning, 2 is below it.
    expect(bars).toEqual([
      'chart-bar seg-critical',
      'chart-bar seg-critical',
      'chart-bar seg-warning',
      'chart-bar seg-good',
    ]);
  });

  it('names every colour in a key beside the threshold lines', () => {
    render(<AbsenceBars rows={ROWS} thresholds={THRESHOLDS} />);
    const key = screen.getByRole('list', { name: 'Bar colours: absence standing' });
    expect(within(key).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'Below warning',
      'At warning',
      'At or above drop',
    ]);
    const lines = screen.getByRole('list', { name: 'Absence thresholds' });
    expect(within(lines).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['warning 3', 'drop 6']);
  });

  it('says the standing in words to a screen reader, so colour is never the only signal', () => {
    render(<AbsenceBars rows={ROWS} thresholds={THRESHOLDS} />);
    expect(screen.getByRole('img', { name: 'At Warning: 3 absences, at warning, attended 70% of 10' })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Below Only: 2 absences, below warning, attended 80% of 10' })).toBeInTheDocument();
  });

  it('colours nothing on a guess while the thresholds are still loading', () => {
    const { container } = render(<AbsenceBars rows={ROWS} thresholds={undefined} />);
    for (const bar of container.querySelectorAll('path.chart-bar')) expect(bar).toHaveAttribute('class', 'chart-bar');
    expect(screen.queryByRole('list', { name: 'Bar colours: absence standing' })).not.toBeInTheDocument();
  });
});
