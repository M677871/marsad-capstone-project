import { describe, expect, it, vi } from 'vitest';

import { API_URL, ApiError, apiRequest } from './client.js';

describe('apiRequest', () => {
  it('sends JSON and the bearer token, and returns the parsed body', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 201 }));

    await expect(
      apiRequest('/courses', { method: 'POST', body: { a: 1 }, token: 'tok' }),
    ).resolves.toEqual({ ok: true });

    const [url, init] = fetchSpy.mock.calls[0];
    expect(url).toBe(`${API_URL}/courses`);
    expect(init.method).toBe('POST');
    expect(init.body).toBe('{"a":1}');
    expect(init.headers).toEqual({ 'Content-Type': 'application/json', Authorization: 'Bearer tok' });
  });

  it('turns the SIS error shape into an ApiError with code and details', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: 'validation_error',
            message: 'Request validation failed',
            details: [{ path: 'phone', message: 'Phone must be in E.164 format' }],
          },
        }),
        { status: 400 },
      ),
    );
    const error = await apiRequest('/x').catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 400,
      code: 'validation_error',
      message: 'Request validation failed',
      details: [{ path: 'phone', message: 'Phone must be in E.164 format' }],
    });
  });

  it('reports an unreachable API clearly', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));
    const error = await apiRequest('/x').catch((e) => e);
    expect(error.code).toBe('network_error');
    expect(error.message).toContain(API_URL);
  });

  it('returns null for 204 No Content', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }));
    await expect(apiRequest('/x', { method: 'DELETE' })).resolves.toBeNull();
  });
});
