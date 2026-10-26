import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '../../../shared/api/http.js';
import { fetchClipBlob } from './clips.service.js';

afterEach(() => vi.restoreAllMocks());

/** A server that answers byte ranges of `bytes`, the way the clip stream endpoint does. */
function rangeServer(bytes, calls) {
  return async (input, init = {}) => {
    calls.push({ url: String(input), headers: init.headers ?? {} });
    const [, from, to] = /bytes=(\d+)-(\d+)/.exec(init.headers.Range);
    const start = Number(from);
    const end = Math.min(Number(to), bytes.length - 1);
    return new Response(bytes.slice(start, end + 1), {
      status: 206,
      headers: { 'Content-Type': 'video/mp4', 'Content-Range': `bytes ${start}-${end}/${bytes.length}` },
    });
  };
}

describe('downloading a clip', () => {
  it('fetches it in byte ranges, with the token in a header and never in the URL', async () => {
    const bytes = Uint8Array.from({ length: 250 }, (_, i) => i);
    const calls = [];
    vi.spyOn(globalThis, 'fetch').mockImplementation(rangeServer(bytes, calls));

    const blob = await fetchClipBlob({ token: 'secret-token', examId: 'e1', eventId: 'v1', chunkBytes: 100 });

    expect(calls.map((call) => call.headers.Range)).toEqual([
      'bytes=0-99',
      'bytes=100-199',
      'bytes=200-299',
    ]);
    for (const call of calls) {
      expect(call.headers.Authorization).toBe('Bearer secret-token');
      expect(call.url).not.toContain('secret-token');
      expect(call.url).toMatch(/\/api\/exams\/e1\/events\/v1\/clip\/stream$/);
    }
    expect(new Uint8Array(await blob.arrayBuffer())).toEqual(bytes);
    expect(blob.type).toBe('video/mp4');
  });

  it('takes a whole-file answer in one request', async () => {
    const calls = [];
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      calls.push(init.headers);
      return new Response(new Uint8Array([1, 2, 3]), { status: 200 });
    });
    const blob = await fetchClipBlob({ token: 't', examId: 'e1', eventId: 'v1' });
    expect(calls).toHaveLength(1);
    expect(blob.size).toBe(3);
  });

  it('turns a refusal into the server’s own reason', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({ error: { code: 'clip_not_yours', message: 'Only this student’s own instructor…' } }),
        { status: 403 },
      ),
    );
    const refused = fetchClipBlob({ token: 't', examId: 'e1', eventId: 'v1' });
    await expect(refused).rejects.toBeInstanceOf(ApiError);
    await expect(refused).rejects.toMatchObject({ status: 403, code: 'clip_not_yours' });
  });
});
