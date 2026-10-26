// Data access for reports: one TanStack Query hook per view of the workspace and of a student's
// own record, and the export download. Every request goes to the server with the caller's
// token; the server decides scope.

import { keepPreviousData, useQuery } from '@tanstack/react-query';

import { API_URL } from '../../../shared/api/config.js';
import { ApiError } from '../../../shared/api/http.js';
import { useAuth } from '../../../shared/auth/context.js';
import { apiFilters, hasScope, toQueryString } from '../utils/filters.js';
import { tableQuery } from '../utils/table.js';

function useGet(key, path, { enabled = true, keepPrevious = false } = {}) {
  const { request } = useAuth();
  return useQuery({
    queryKey: key,
    queryFn: () => request(path),
    enabled,
    placeholderData: keepPrevious ? keepPreviousData : undefined,
  });
}

export function useHistoryIndex() {
  return useGet(['reports-history'], '/api/reports/history');
}

export function useSections(filters) {
  const query = toQueryString({ semester_id: filters.semester, course_id: filters.course });
  return useGet(['reports-sections', query], `/api/reports/sections${query}`, {
    enabled: hasScope(filters),
  });
}

export function useOverview(filters, enabled = true) {
  const query = toQueryString(apiFilters(filters));
  return useGet(['reports-overview', query], `/api/reports/overview${query}`, {
    enabled: enabled && hasScope(filters),
  });
}

export function useMatrix(filters, table, extra, enabled = true) {
  const query = toQueryString({ ...apiFilters(filters), ...tableQuery(table), ...extra });
  return useGet(['reports-matrix', query], `/api/reports/matrix${query}`, {
    enabled: enabled && hasScope(filters),
    keepPrevious: true,
  });
}

export function useStudents(filters, table, extra, enabled = true) {
  const query = toQueryString({ ...apiFilters(filters), ...tableQuery(table), ...extra });
  return useGet(['reports-students', query], `/api/reports/students${query}`, {
    enabled: enabled && hasScope(filters),
    keepPrevious: true,
  });
}

export function useStudentDetail(filters, studentId) {
  const query = toQueryString({ semester_id: filters.semester, course_id: filters.course });
  return useGet(
    ['reports-student', studentId, query],
    `/api/reports/students/${studentId}${query}`,
    { enabled: Boolean(studentId) && hasScope(filters) },
  );
}

export function useExams(filters, table, enabled = true) {
  const query = toQueryString({ ...apiFilters(filters), ...tableQuery(table) });
  return useGet(['reports-exams', query], `/api/reports/exams${query}`, {
    enabled: enabled && hasScope(filters),
    keepPrevious: true,
  });
}

export function useExamStudents(examId, table, extra) {
  const query = toQueryString({ ...tableQuery(table), ...extra });
  return useGet(
    ['reports-exam-students', examId, query],
    `/api/reports/exams/${examId}/students${query}`,
    { enabled: Boolean(examId), keepPrevious: true },
  );
}

export function useSessions(filters, table, extra, enabled = true) {
  const query = toQueryString({ ...apiFilters(filters), ...tableQuery(table), ...extra });
  return useGet(['reports-sessions', query], `/api/reports/sessions${query}`, {
    enabled: enabled && hasScope(filters),
    keepPrevious: true,
  });
}

export function useSessionStudents(sessionId, table) {
  const query = toQueryString(tableQuery(table));
  return useGet(
    ['reports-session-students', sessionId, query],
    `/api/reports/sessions/${sessionId}/students${query}`,
    { enabled: Boolean(sessionId), keepPrevious: true },
  );
}

export function useSemesterSummary(courseId, semesterId) {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['report-semester', courseId, semesterId],
    queryFn: () =>
      request(`/api/reports/semester?course_id=${courseId}&semester_id=${semesterId}`),
  });
}

export function useDailyDigest(courseId, day) {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['report-daily', courseId, day],
    queryFn: () => request(`/api/reports/daily?course_id=${courseId}&date=${day}`),
    enabled: Boolean(day),
  });
}

/** A student's own record: `/api/me/records` takes no student id, so it is only ever theirs. */
export function useMyRecords() {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['my-records'],
    queryFn: () => request('/api/me/records'),
  });
}

function filenameFrom(disposition, fallback) {
  const match = /filename="([^"]+)"/.exec(disposition ?? '');
  return match ? match[1] : fallback;
}

/**
 * Download one export. The file is fetched with the caller's token — the server runs the same
 * access checks as for the view — and handed to the browser as a download.
 */
export async function downloadExport(token, path, query) {
  const response = await fetch(`${API_URL}${path}${toQueryString(query)}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    const error = await response
      .json()
      .then((body) => body?.error)
      .catch(() => null);
    throw new ApiError(
      response.status,
      error?.code ?? 'http_error',
      error?.message ?? `The export failed (status ${response.status}).`,
    );
  }
  const name = filenameFrom(
    response.headers.get('Content-Disposition'),
    `mrsad-report.${query.format}`,
  );
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return name;
}
