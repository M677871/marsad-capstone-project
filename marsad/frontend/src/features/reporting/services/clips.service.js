import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

export function useClip(examId, eventId, enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['clip', examId, eventId],
    queryFn: () => request(`/api/exams/${examId}/events/${eventId}/clip`),
    enabled,
    retry: false,
  });
}

export function useReviewFlag(examId) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ eventId, decision }) =>
      request(`/api/exams/${examId}/events/${eventId}`, {
        method: 'PATCH',
        body: { review_status: decision },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['exam', examId] });
      queryClient.invalidateQueries({ queryKey: ['exams', 'awaiting-review'] });
      queryClient.invalidateQueries({ queryKey: ['clip', examId] });
      queryClient.invalidateQueries({
        predicate: (query) => String(query.queryKey[0]).startsWith('reports'),
      });
    },
  });
}
