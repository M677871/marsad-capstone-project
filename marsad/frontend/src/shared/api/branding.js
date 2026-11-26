import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../auth/context.js';

export function useBranding() {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['branding'],
    queryFn: () => request('/api/branding'),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
