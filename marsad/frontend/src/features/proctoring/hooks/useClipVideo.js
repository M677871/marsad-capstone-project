import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { fetchClipBlob } from '../services/clips.service.js';

export function useClipVideo(examId, eventId) {
  const { token } = useAuth();
  // Fetched once per opening and never kept in the cache: each viewing is a fresh, logged request.
  const download = useQuery({
    queryKey: ['clip-video', examId, eventId],
    queryFn: ({ signal }) => fetchClipBlob({ token, examId, eventId, signal }),
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
  });
  const url = useMemo(
    () => (download.data ? URL.createObjectURL(download.data) : null),
    [download.data],
  );
  useEffect(() => () => url && URL.revokeObjectURL(url), [url]);
  return { url, error: download.error, loading: download.isLoading };
}
