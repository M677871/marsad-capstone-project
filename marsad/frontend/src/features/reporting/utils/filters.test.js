import { describe, expect, it } from 'vitest';

import {
  apiFilters,
  dateRangeProblem,
  hasScope,
  readFilters,
  readTab,
  toQueryString,
  withChanges,
} from './filters.js';

const params = (text) => new URLSearchParams(text);

describe('workspace filters in the URL', () => {
  it('reads every filter, blank when absent', () => {
    expect(readFilters(params('semester=s1&course=c1&from=2026-09-01'))).toEqual({
      semester: 's1',
      course: 'c1',
      section: '',
      from: '2026-09-01',
      to: '',
    });
  });

  it('ignores a date that is not a calendar date', () => {
    expect(readFilters(params('from=yesterday&to=2026-13')).from).toBe('');
    expect(readFilters(params('from=yesterday&to=2026-13')).to).toBe('');
  });

  it('opens on Overview unless a known tab is asked for', () => {
    expect(readTab(params(''))).toBe('overview');
    expect(readTab(params('tab=matrix'))).toBe('matrix');
    expect(readTab(params('tab=nonsense'))).toBe('overview');
  });

  it('clears the narrower choices when a broader one changes', () => {
    const before = params('semester=s1&course=c1&section=a&student=st1&tab=students&from=2026-09-01');
    const next = withChanges(before, { course: 'c2' });
    expect(next.get('course')).toBe('c2');
    expect(next.has('section')).toBe(false);
    expect(next.has('student')).toBe(false);
    // Unrelated choices survive: the tab and the dates are not the course's.
    expect(next.get('tab')).toBe('students');
    expect(next.get('from')).toBe('2026-09-01');
  });

  it('keeps the narrower choices when the broader one is set to what it already was', () => {
    const before = params('semester=s1&course=c1&section=a');
    expect(withChanges(before, { course: 'c1' }).get('section')).toBe('a');
  });

  it('removes a filter that is emptied', () => {
    expect(withChanges(params('from=2026-09-01&to=2026-09-30'), { from: '', to: '' }).toString()).toBe('');
  });

  it('asks the API only for what is set', () => {
    expect(apiFilters({ semester: 's1', course: 'c1', section: '', from: '', to: '2026-09-30' })).toEqual({
      semester_id: 's1',
      course_id: 'c1',
      to: '2026-09-30',
    });
  });

  it('needs a semester and a course before anything can be asked', () => {
    expect(hasScope({ semester: 's1', course: '' })).toBe(false);
    expect(hasScope({ semester: 's1', course: 'c1' })).toBe(true);
  });

  it('says when the date range is backwards', () => {
    expect(dateRangeProblem({ from: '2026-09-30', to: '2026-09-01' })).toMatch(/after the end/);
    expect(dateRangeProblem({ from: '2026-09-01', to: '2026-09-30' })).toBeNull();
  });

  it('builds a query string, joining lists and skipping blanks', () => {
    expect(toQueryString({ a: '1', b: '', c: null, columns: ['name', 'absences'] })).toBe(
      '?a=1&columns=name%2Cabsences',
    );
    expect(toQueryString({})).toBe('');
  });
});
