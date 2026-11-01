import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { DIRECTOR_ME, SESSION_KEY, mockApi, renderApp } from './test/utils.jsx';

describe('director console access', () => {
  it('sends anonymous visitors to the sign-in page', () => {
    mockApi({});
    renderApp('/students');
    expect(screen.getByRole('heading', { name: 'Mock SIS — Sign in' })).toBeInTheDocument();
  });

  it('shows the console with the university name and all five sections for a director', async () => {
    mockApi({
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1/students': [200, []],
    });
    renderApp('/students', { session: { token: 'dir' } });

    expect(await screen.findByRole('heading', { name: 'Students' })).toBeInTheDocument();
    expect(screen.getByText(/Demo University/)).toBeInTheDocument();
    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect([...nav.querySelectorAll('a')].map((a) => a.textContent)).toEqual([
      'University',
      'Students',
      'Instructors',
      'Courses',
      'Sections',
    ]);
  });

  it('drops a stored session that does not belong to a director', async () => {
    mockApi({
      'GET /auth/me': [200, { ...DIRECTOR_ME, user: { ...DIRECTOR_ME.user, role: 'student' } }],
    });
    renderApp('/students', { session: { token: 'student-token' } });
    expect(await screen.findByRole('heading', { name: 'Mock SIS — Sign in' })).toBeInTheDocument();
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it('signs out when the SIS rejects an expired token', async () => {
    mockApi({
      'GET /auth/me': [401, { error: { code: 'unauthorized', message: 'Invalid or expired token' } }],
    });
    renderApp('/courses', { session: { token: 'expired' } });
    expect(await screen.findByRole('heading', { name: 'Mock SIS — Sign in' })).toBeInTheDocument();
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it('signs out from the header', async () => {
    mockApi({
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1/courses': [200, []],
    });
    renderApp('/courses', { session: { token: 'dir' } });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Sign out' }));
    await waitFor(() => expect(sessionStorage.getItem(SESSION_KEY)).toBeNull());
    expect(await screen.findByRole('heading', { name: 'Mock SIS — Sign in' })).toBeInTheDocument();
  });
});
