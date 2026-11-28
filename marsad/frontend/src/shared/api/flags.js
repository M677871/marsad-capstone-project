import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';

import { useAuth } from '../auth/context.js';
import { EXAMS_AWAITING_REVIEW_KEY, EXAMS_KEY, examKey } from './query-keys.js';
import { openEventStream } from './ws.js';

// How many proctoring flags wait for a person's review, across every exam this user can see.
// No single endpoint says so: an ended exam reports its own count (/api/exams/awaiting-review),
// and a running exam's count is read from its live state (/api/exams/:id). The cache entries are
// the Proctoring page's own, so a review made there updates this count at once. New flags arrive
// over /ws/events; the 60-second refetch covers a dropped connection.
// subscribe: false for a second reader on the same page (the header already listens).
export function useUnreviewedFlagCount({ subscribe = true } = {}) {
  const { me, request, token } = useAuth();
  const queryClient = useQueryClient();
  const enabled = me?.role === 'instructor' || me?.role === 'director';

  const running = useQuery({
    queryKey: EXAMS_KEY,
    queryFn: () => request('/api/exams'),
    enabled,
    refetchInterval: 60_000,
  });
  const ended = useQuery({
    queryKey: EXAMS_AWAITING_REVIEW_KEY,
    queryFn: () => request('/api/exams/awaiting-review'),
    enabled,
    refetchInterval: 60_000,
  });
  const runningIds = enabled && Array.isArray(running.data) ? running.data.map((exam) => exam.id) : [];
  const live = useQueries({
    queries: runningIds.map((id) => ({
      queryKey: examKey(id),
      queryFn: () => request(`/api/exams/${id}`),
      refetchInterval: 60_000,
    })),
  });

  useEffect(() => {
    if (!subscribe || !enabled || !token) return undefined;
    return openEventStream({
      token,
      onEvent: (event) => {
        if (event.type?.startsWith('proctoring.') && event.exam_id) {
          queryClient.invalidateQueries({ queryKey: examKey(event.exam_id) });
        } else if (event.type?.startsWith('exam.')) {
          queryClient.invalidateQueries({ queryKey: EXAMS_KEY });
        }
      },
    });
  }, [subscribe, enabled, token, queryClient]);

  if (!enabled) return { total: 0, perExam: new Map(), loaded: false };
  const perExam = new Map();
  for (const exam of Array.isArray(ended.data) ? ended.data : []) {
    perExam.set(exam.id, exam.unreviewed_count ?? 0);
  }
  for (const result of live) {
    const state = result.data;
    if (!state?.exam) continue;
    const open = (state.events ?? []).filter((event) => event.review_status === 'unreviewed');
    perExam.set(state.exam.id, open.length);
  }
  let total = 0;
  for (const count of perExam.values()) total += count;
  return { total, perExam, loaded: running.isSuccess && ended.isSuccess };
}
