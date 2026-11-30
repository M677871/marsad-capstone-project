import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { INSTRUCTOR_ME, mockApi } from '../../test/utils.jsx';
import { AuthProvider } from './AuthContext.jsx';
import { useAuth } from './context.js';

// Answers are cached by what was asked, not by who asked. Two people can use one browser tab one
// after the other (a lab computer, a shared office), so a change of user must forget every
// cached answer, or the next user briefly sees, and acts on, the previous user's data.
function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(['reports-history'], { semesters: ['the previous user’s courses'] });
  client.setQueryData(['dashboard', 'today'], { sessions: ['the previous user’s classes'] });
  const auth = {};
  function Probe() {
    Object.assign(auth, useAuth());
    return null;
  }
  render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>,
  );
  return { client, auth };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('a change of user forgets every cached answer', () => {
  it('when the user signs out', () => {
    const { client, auth } = mount();
    act(() => auth.signOut());
    expect(client.getQueryCache().getAll()).toEqual([]);
  });

  it('when someone signs in', async () => {
    mockApi({
      'POST /api/auth/login': [200, { kind: 'sis', access_token: 'next-users-token', token_type: 'bearer', expires_in: 3600 }],
      'GET /api/me': [200, INSTRUCTOR_ME],
    });
    const { client, auth } = mount();
    await act(() => auth.signIn('next.user@demo-university.example', 'a password'));
    expect(client.getQueryData(['reports-history'])).toBeUndefined();
    expect(client.getQueryData(['dashboard', 'today'])).toBeUndefined();
  });
});
