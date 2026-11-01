// Data access for the dashboard: today's sessions that have not finished yet (spec §4.11), and
// the drop decisions waiting for an instructor (spec §4.6).

import { useQuery } from '@tanstack/react-query';

import { TODAY_KEY } from '../../../shared/api/query-keys.js';
import { useAuth } from '../../../shared/auth/context.js';

export const DROP_PROMPTS_KEY = ['drop-prompts'];

export function useToday() {
  const { request } = useAuth();
  return useQuery({
    queryKey: TODAY_KEY,
    queryFn: () => request('/api/dashboard/today'),
    refetchInterval: 60_000,
  });
}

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
