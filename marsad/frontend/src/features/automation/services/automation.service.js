// Data access for absence automation: a course's thresholds, the drop decision prompts, and the
// notifications log with each channel's status. Reads are query hooks; a write is a plain call
// the page makes with its own `request`, inside its own mutation.

import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

export const automationConfigKey = (courseId) => ['automation-config', courseId];
export const DROP_PROMPTS_KEY = ['drop-prompts'];
export const NOTIFICATIONS_KEY = ['notifications'];

export function useAutomationConfig(courseId) {
  const { request } = useAuth();
  return useQuery({
    queryKey: automationConfigKey(courseId),
    queryFn: () => request(`/api/courses/${courseId}/automation-config`),
  });
}

export const saveAutomationConfig = (request, courseId, body) =>
  request(`/api/courses/${courseId}/automation-config`, { method: 'PUT', body });

/** The drop decisions waiting for this instructor, checked again every minute. */
export function useDropPrompts(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: DROP_PROMPTS_KEY,
    queryFn: () => request('/api/drop-prompts'),
    enabled,
    refetchInterval: 60_000,
  });
}

/** Yes drops the student in the SIS first and only then in Mrsad; the server does both. */
export const answerDropPrompt = (request, id, decision) =>
  request(`/api/drop-prompts/${id}/decision`, { method: 'POST', body: { decision } });

export function useNotifications(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: NOTIFICATIONS_KEY,
    queryFn: () => request('/api/notifications'),
    enabled,
  });
}

export function useNotificationChannels(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['notification-channels'],
    queryFn: () => request('/api/notifications/channels'),
    enabled,
  });
}
