import { API_URL } from '../../config/env.js';
import { ApiError } from './http.js';
import { streamPath, totalFromContentRange } from '../utils/clip-state.js';

export const CLIP_CHUNK_BYTES = 2 * 1024 * 1024;

async function errorFrom(response) {
  const body = await response.json().catch(() => null);
  return new ApiError(
    response.status,
    body?.error?.code ?? 'http_error',
    body?.error?.message ?? `The clip could not be loaded (status ${response.status}).`,
  );
}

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
    const part = await response.arrayBuffer();
    parts.push(part);
    if (response.status !== 206) break;
    const total = totalFromContentRange(response.headers.get('Content-Range'));
    start += part.byteLength;
    if (total === null || start >= total || part.byteLength === 0) break;
  }
  return new Blob(parts, { type: 'video/mp4' });
}
