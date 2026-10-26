// Data access for evidence clips.
//
// The video is fetched with the caller's token in the Authorization header — never in the URL,
// the same rule as the WebSockets — in HTTP byte ranges, and played from a local blob: URL that
// dies with the page. There is no public or long-lived link to a clip anywhere.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { API_URL } from '../../../shared/api/config.js';
import { ApiError } from '../../../shared/api/http.js';
import { useAuth } from '../../../shared/auth/context.js';
import { streamPath, totalFromContentRange } from '../utils/clip-state.js';

/** Bigger than any clip the defaults produce (a 45 s full-frame clip is a few hundred KB). */
export const CLIP_CHUNK_BYTES = 2 * 1024 * 1024;

async function errorFrom(response) {
  const body = await response.json().catch(() => null);
  return new ApiError(
    response.status,
    body?.error?.code ?? 'http_error',
    body?.error?.message ?? `The clip could not be loaded (status ${response.status}).`,
  );
}

/**
 * Download one clip in byte ranges and return it as a Blob. Each request is logged by the
 * server as a playback; with the default chunk size a whole clip is one request.
 */
export async function fetchClipBlob({ token, examId, eventId, chunkBytes = CLIP_CHUNK_BYTES, signal }) {
  const url = `${API_URL}${streamPath(examId, eventId)}`;
  const parts = [];
  let start = 0;
  for (;;) {
    const response = await fetch(url, {
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        Range: `bytes=${start}-${start + chunkBytes - 1}`,
      },
      signal,
    });
    if (!response.ok) throw await errorFrom(response);
    // Raw bytes, joined once at the end: any Blob implementation accepts ArrayBuffers.
    const part = await response.arrayBuffer();
    parts.push(part);
    if (response.status !== 206) break; // the server sent the whole file at once
    const total = totalFromContentRange(response.headers.get('Content-Range'));
    start += part.byteLength;
    if (total === null || start >= total || part.byteLength === 0) break;
  }
  return new Blob(parts, { type: 'video/mp4' });
}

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

/** "Flag incident" on a seat (student_id) or a whole camera (camera_id). */
export function useFlagIncident(examId) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (target) => request(`/api/exams/${examId}/flags`, { method: 'POST', body: target }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['exam', examId] }),
  });
}
