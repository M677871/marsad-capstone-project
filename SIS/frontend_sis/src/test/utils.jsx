import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';

import App from '../App.jsx';
import { AuthProvider } from '../auth/AuthContext.jsx';

export const SESSION_KEY = 'mock-sis.console-session';

export const DIRECTOR_ME = {
  user: { id: 'u-dir', email: 'director@uni.example', role: 'director', university_id: 'uni-1', phone: null },
  profile: { id: 'd-1', name: 'Amine Bitar', department: 'CS' },
  university: { id: 'uni-1', name: 'Demo University', logo_url: null, created_at: '2026-09-17T00:00:00.000Z' },
};

/**
 * Replaces fetch with an in-memory SIS API for component tests. `routes` maps
 * "METHOD /path" to either [status, json] or a function ({ body, url, headers }) => [status, json].
 * Every call is recorded in `calls`.
 */
export function mockApi(routes) {
  const calls = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
    const url = new URL(input);
    const method = init.method ?? 'GET';
    const body = init.body ? JSON.parse(init.body) : undefined;
    const headers = init.headers ?? {};
    calls.push({ method, path: url.pathname, search: url.search, body, headers });
    const handler = routes[`${method} ${url.pathname}`];
    if (!handler) {
      return new Response(
        JSON.stringify({ error: { code: 'not_found', message: `No mock for ${method} ${url.pathname}` } }),
        { status: 404 },
      );
    }
    const [status, json] = typeof handler === 'function' ? handler({ body, url, headers }) : handler;
    return new Response(status === 204 ? null : JSON.stringify(json), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  });
  return { calls };
}

export function renderApp(path, { session } = {}) {
  if (session) sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}
