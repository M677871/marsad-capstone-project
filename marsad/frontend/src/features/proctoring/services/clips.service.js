import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

export function useClipPolicy() {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['clip-policy'],
    queryFn: () => request('/api/proctoring/clip-policy'),
    staleTime: 5 * 60_000,
    retry: false,
  });
}

export function useFlagIncident(examId) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (target) => request(`/api/exams/${examId}/flags`, { method: 'POST', body: target }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['exam', examId] }),
  });
}
