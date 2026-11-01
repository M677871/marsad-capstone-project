// Data access for evidence clips during an exam: what is recorded and for how long, and an
// instructor's own "Flag incident". The video is fetched by shared/api/clips.js; a flag's clip
// and its review are the reports'.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

/** What is recorded and for how long: shown on the exam start screen. */
export function useClipPolicy() {
  const { request } = useAuth();
  return useQuery({
    queryKey: ['clip-policy'],
    queryFn: () => request('/api/proctoring/clip-policy'),
    staleTime: 5 * 60_000,
    retry: false,
  });
}

/** "Flag incident" on a seat (student_id) or a whole camera (camera_id). */
export function useFlagIncident(examId) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (target) => request(`/api/exams/${examId}/flags`, { method: 'POST', body: target }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['exam', examId] }),
  });
}
