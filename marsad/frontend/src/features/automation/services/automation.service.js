import { useQuery } from '@tanstack/react-query';

import { NOTIFICATIONS_KEY } from '../../../shared/api/query-keys.js';
import { useAuth } from '../../../shared/auth/context.js';

export const automationConfigKey = (courseId) => ['automation-config', courseId];

export function useAutomationConfig(courseId) {
  const { request } = useAuth();
  return useQuery({
    queryKey: automationConfigKey(courseId),
    queryFn: () => request(`/api/courses/${courseId}/automation-config`),
  });
}

export const saveAutomationConfig = (request, courseId, body) =>
  request(`/api/courses/${courseId}/automation-config`, { method: 'PUT', body });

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
