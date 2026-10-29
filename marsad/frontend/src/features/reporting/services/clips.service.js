// Data access for a flag's evidence clip in the reports: the clip's details, and the
// instructor's decision on the flag. The video itself comes from shared/api/clips.js.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

/** One flag's clip, asked for only when someone opens it (the report's event rows). */
export function useClip(examId, eventId, enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['clip', examId, eventId],
    queryFn: () => request(`/api/exams/${examId}/events/${eventId}/clip`),
    enabled,
    retry: false,
  });
}

/**
 * Confirm or dismiss a flag. Whatever shows flags — the live exam, the reports — is reloaded,
 * because the decision also moves the clip's retention date.
 */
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
