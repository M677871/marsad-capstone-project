import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../auth/context.js';

/**
 * The university's name and logo (GET /api/branding). The logo is never hardcoded: it is fetched
 * live from the SIS via the Mrsad API.
 */
export function useBranding() {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['branding'],
    queryFn: () => request('/api/branding'),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
