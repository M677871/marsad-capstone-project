import { useQuery } from '@tanstack/react-query';

import { TODAY_KEY } from '../../../shared/api/query-keys.js';
import { useAuth } from '../../../shared/auth/context.js';

export const ATTENDANCE_KEY = ['attendance'];
export const CURRENT_SESSION_KEY = ['attendance', 'current'];
export const ADHOC_SESSIONS_KEY = ['adhoc-sessions'];
export const attendanceSessionKey = (sessionId) => ['attendance', 'session', sessionId];

export function useCurrentSession(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: CURRENT_SESSION_KEY,
    queryFn: () => request('/api/attendance/current'),
    refetchInterval: 60_000,
    enabled,
  });
}

/**
 * Today's timetable, the same query the dashboard reads (one cache entry), so an empty "right now"
 * can still say what comes next.
 */
export function useTodaySchedule() {
  const { request } = useAuth();
  return useQuery({
    queryKey: TODAY_KEY,
    queryFn: () => request('/api/dashboard/today'),
    refetchInterval: 60_000,
  });
}

export function useAdhocSessions() {
  const { request } = useAuth();
  return useQuery({
    queryKey: ADHOC_SESSIONS_KEY,
    queryFn: () => request('/api/adhoc-sessions'),
  });
}

export function usePendingFinalization() {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['attendance', 'pending'],
    queryFn: () => request('/api/attendance/pending-finalization'),
  });
}

export function useAttendanceSession(sessionId) {
  const { request } = useAuth();
  return useQuery({
    queryKey: attendanceSessionKey(sessionId),
    queryFn: () => request(`/api/attendance/sessions/${sessionId}`),
    refetchInterval: 15_000,
  });
}

export const startAttendanceSession = (request, sessionKey) =>
  request('/api/attendance/sessions', { method: 'POST', body: { session_key: sessionKey } });

export const createAdhocSession = (request, body) =>
  request('/api/adhoc-sessions', { method: 'POST', body });

export const deleteAdhocSession = (request, id) =>
  request(`/api/adhoc-sessions/${id}`, { method: 'DELETE' });

export const endAttendanceSession = (request, sessionId) =>
  request(`/api/attendance/sessions/${sessionId}/end`, { method: 'POST' });

export const finalizeAttendanceSession = (request, sessionId) =>
  request(`/api/attendance/sessions/${sessionId}/finalize`, { method: 'POST' });

export const overrideRecord = (request, sessionId, studentId, status) =>
  request(`/api/attendance/sessions/${sessionId}/records/${studentId}`, {
    method: 'PATCH',
    body: { status },
  });

export const confirmRecord = (request, sessionId, studentId) =>
  request(`/api/attendance/sessions/${sessionId}/records/${studentId}/confirm`, {
    method: 'POST',
  });

export const answerSuggestion = (request, sessionId, studentId, decision) =>
  request(`/api/attendance/sessions/${sessionId}/suggestions/${studentId}`, {
    method: 'POST',
    body: { decision },
  });
