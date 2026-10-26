// The workspace's filters and navigation, kept in the URL so any view can be bookmarked and the
// back button works: Semester → Course → Section, a date range, the tab, and what is open.

export const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'matrix', label: 'Attendance Matrix' },
  { key: 'students', label: 'Students' },
  { key: 'exams', label: 'Exams' },
  { key: 'sessions', label: 'Sessions' },
];

const FILTER_KEYS = ['semester', 'course', 'section', 'from', 'to'];
// Choosing a broader filter invalidates the narrower ones below it.
const RESETS = {
  semester: ['course', 'section', 'student', 'exam', 'session'],
  course: ['section', 'student', 'exam', 'session'],
  section: ['student', 'exam', 'session'],
};
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** The current filters, read from URL search params. Missing values are ''. */
export function readFilters(params) {
  const filters = Object.fromEntries(FILTER_KEYS.map((key) => [key, params.get(key) ?? '']));
  for (const key of ['from', 'to']) {
    if (filters[key] && !ISO_DATE.test(filters[key])) filters[key] = '';
  }
  return filters;
}

export function readTab(params) {
  const tab = params.get('tab');
  return TABS.some((t) => t.key === tab) ? tab : 'overview';
}

/**
 * New search params with `patch` applied. Empty values remove their key, and changing a filter
 * clears the ones that depended on it (a section belongs to a course, a student to a course).
 */
export function withChanges(params, patch) {
  const next = new URLSearchParams(params);
  for (const [key, value] of Object.entries(patch)) {
    if (value === '' || value === null || value === undefined) next.delete(key);
    else next.set(key, value);
    if (params.get(key) !== (value ?? null)) {
      for (const dependent of RESETS[key] ?? []) {
        if (!(dependent in patch)) next.delete(dependent);
      }
    }
  }
  return next;
}

/** The query string the API expects for these filters (omitting what is unset). */
export function apiFilters(filters) {
  const query = { semester_id: filters.semester, course_id: filters.course };
  if (filters.section) query.section_id = filters.section;
  if (filters.from) query.from = filters.from;
  if (filters.to) query.to = filters.to;
  return query;
}

export function hasScope(filters) {
  return Boolean(filters.semester && filters.course);
}

export function dateRangeProblem(filters) {
  return filters.from && filters.to && filters.from > filters.to
    ? 'The start date is after the end date.'
    : null;
}

export function toQueryString(query) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue;
    if (Array.isArray(value)) {
      if (value.length) params.set(key, value.join(','));
    } else {
      params.set(key, String(value));
    }
  }
  const text = params.toString();
  return text ? `?${text}` : '';
}
