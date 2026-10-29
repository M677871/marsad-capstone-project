// Fetching an evidence clip's video (the proctoring page and the reports both play clips).
//
// The video is fetched with the caller's token in the Authorization header — never in the URL,
// the same rule as the WebSockets — in HTTP byte ranges, and played from a local blob: URL that
// dies with the page. There is no public or long-lived link to a clip anywhere.

import { API_URL } from '../../config/env.js';
import { ApiError } from './http.js';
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
