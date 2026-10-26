import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';

import App from '../App.jsx';
import { AuthProvider } from '../shared/auth/AuthContext.jsx';

export const SESSION_KEY = 'mrsad.session';

export const INSTRUCTOR_ME = {
  role: 'instructor',
  sis_user_id: 'USR-I1',
  token_expires_at: '2026-12-31T00:00:00Z',
  university: { id: 'uni-1', sis_university_id: 'U1', name: 'Demo University', timezone: 'Asia/Beirut' },
  profile: { type: 'instructor', id: 'i-1', sis_instructor_id: 'I1', name: 'Dr. Ahmad Khalil', email: 'a@u.example' },
};

export const DIRECTOR_ME = {
  role: 'director',
  sis_user_id: 'USR-DIR',
  token_expires_at: '2026-12-31T00:00:00Z',
  university: { id: 'uni-1', sis_university_id: 'U1', name: 'Demo University', timezone: 'Asia/Beirut' },
  profile: { type: 'director', id: null, name: 'Dana Director', email: 'dir@u.example' },
};

export const STUDENT_ME = {
  role: 'student',
  sis_user_id: 'USR-ST1',
  token_expires_at: '2026-12-31T00:00:00Z',
  university: INSTRUCTOR_ME.university,
  profile: { type: 'student', id: 'st-1', sis_student_id: 'ST1', name: 'Sara Nassar', student_number: 'S1', status: 'active' },
};

export const BRANDING = {
  university_id: 'uni-1',
  name: 'Demo University',
  logo_url: 'http://localhost:4000/static/logos/demo-university.svg',
};

export const SESSION = {
  key: 'schedule:c-1:2026-09-21:0800-0930',
  source: 'schedule',
  course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
  semester_id: 'sem-1',
  sections: [
    { id: 's-1', section_name: 'A', room: 'B201' },
    { id: 's-2', section_name: 'B', room: 'B202' },
  ],
  instructor: { id: 'i-1', name: 'Dr. Ahmad Khalil' },
  rooms: ['B201', 'B202'],
  date: '2026-09-21',
  start_time: '08:00',
  end_time: '09:30',
  starts_at: '2026-09-21T05:00:00Z',
  ends_at: '2026-09-21T06:30:00Z',
  state: 'in_progress',
  adhoc_session_id: null,
};

/** Replaces fetch with an in-memory Mrsad API. Routes map "METHOD /path" to [status, json]. */
export function mockApi(routes) {
  const calls = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
    const url = new URL(input);
    const method = init.method ?? 'GET';
    // Enrollment posts multipart FormData; everything else posts JSON.
    const isForm = typeof FormData !== 'undefined' && init.body instanceof FormData;
    const body = init.body && !isForm ? JSON.parse(init.body) : undefined;
    const form = isForm ? init.body : undefined;
    calls.push({
      method,
      path: url.pathname,
      search: url.search,
      body,
      form,
      headers: init.headers ?? {},
    });
    const handler = routes[`${method} ${url.pathname}`];
    if (!handler) {
      return new Response(
        JSON.stringify({ error: { code: 'not_found', message: `No mock for ${method} ${url.pathname}` } }),
        { status: 404 },
      );
    }
    const [status, json] = typeof handler === 'function' ? handler({ body, form, url }) : handler;
    return new Response(status === 204 ? null : JSON.stringify(json), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  });
  return { calls };
}

export function renderApp(path, { session } = {}) {
  if (session) sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

export const sisSession = { kind: 'sis', token: 'sis-token' };
export const adminSession = { kind: 'admin', token: 'admin-token' };
