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

export function useDropPrompts(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: DROP_PROMPTS_KEY,
    queryFn: () => request('/api/drop-prompts'),
    enabled,
    refetchInterval: 60_000,
  });
}

export const answerDropPrompt = (request, id, decision) =>
  request(`/api/drop-prompts/${id}/decision`, { method: 'POST', body: { decision } });
