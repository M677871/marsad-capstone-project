import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../auth/context.js';

/**
 * The sections the caller can see (GET /api/sections): every section for a director, their own
 * for an instructor. Attendance, proctoring and the automation settings each pick from this list,
 * and share its one cache entry.
 */
export function useVisibleSections(enabled) {
  const { request } = useAuth();
  return useQuery({ queryKey: ['sections'], queryFn: () => request('/api/sections'), enabled });
}
