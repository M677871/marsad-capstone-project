// Data access for the dashboard: today's sessions that have not finished yet (spec §4.11).

import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

/** Attendance invalidates this too: an extra session created for today belongs on the dashboard. */
export const TODAY_KEY = ['dashboard', 'today'];

export function useToday() {
  const { request } = useAuth();
  return useQuery({
    queryKey: TODAY_KEY,
    queryFn: () => request('/api/dashboard/today'),
    refetchInterval: 60_000,
  });
}
