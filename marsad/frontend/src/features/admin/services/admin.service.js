import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

export const UNIVERSITIES_KEY = ['admin', 'universities'];

export function useUniversities(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: UNIVERSITIES_KEY,
    queryFn: () => request('/api/admin/universities'),
    enabled,
  });
}

export const onboardUniversity = (request, body) =>
  request('/api/admin/universities', { method: 'POST', body });

export const syncUniversity = (request, id) =>
  request(`/api/admin/universities/${id}/sync`, { method: 'POST' });

export const setUniversityActive = (request, id, isActive) =>
  request(`/api/admin/universities/${id}`, { method: 'PATCH', body: { is_active: isActive } });
