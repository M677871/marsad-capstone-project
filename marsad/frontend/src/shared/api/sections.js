import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../auth/context.js';

export function useVisibleSections(enabled) {
  const { request } = useAuth();
  return useQuery({ queryKey: ['sections'], queryFn: () => request('/api/sections'), enabled });
}
