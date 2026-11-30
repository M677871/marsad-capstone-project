import { describe, expect, it } from 'vitest';

import { STANDING, standingOf } from './standing.js';

const THRESHOLDS = { warning: 3, drop: 6 };

describe('absence standing', () => {
  it('uses the same bands as the server: at or above drop, else at or above warning', () => {
    expect([0, 2, 3, 5, 6, 20].map((n) => standingOf(n, THRESHOLDS).key)).toEqual([
      'ok', 'ok', 'warning', 'warning', 'drop', 'drop',
    ]);
  });

  it('colours nothing until the thresholds are known', () => {
    expect(standingOf(9, undefined)).toBeNull();
  });

  it('names each band and pairs it with the status colours, never colour alone', () => {
    expect(STANDING.map((band) => [band.label, band.className])).toEqual([
      ['Below warning', 'seg-good'],
      ['At warning', 'seg-warning'],
      ['At or above drop', 'seg-critical'],
    ]);
  });
});
