import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { navigateAway } from '../auth/navigation.js';
import { DIRECTOR_ME, SESSION_KEY, mockApi, renderApp } from '../test/utils.jsx';

vi.mock('../auth/navigation.js', () => ({ navigateAway: vi.fn() }));

const CALLBACK = 'http://localhost:5174/auth/callback';
const hostedPath = (params) => `/login?${new URLSearchParams(params).toString()}`;

async function signIn(email = 'sara@uni.example', password = 'correct-password') {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Email'), email);
  await user.type(screen.getByLabelText('Password'), password);
  await user.click(screen.getByRole('button', { name: 'Sign in' }));
  return user;
}

beforeEach(() => {
  vi.mocked(navigateAway).mockReset();
});

it.each([
  ['director console', '/login'],
  ['hosted sign-in', hostedPath({ redirect_uri: CALLBACK, state: 's' })],
])('toggles visibility without submitting on %s', async (_mode, path) => {
  const { calls } = mockApi({});
  renderApp(path);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Email'), 'sara@uni.example');
  const password = screen.getByLabelText('Password');
  expect(password).toHaveAttribute('type', 'password');
  expect(password).toHaveAttribute('autocomplete', 'current-password');
  await user.type(password, 'example-password');
  await user.tab();
  const toggle = screen.getByRole('button', { name: 'Show password' });
  expect(toggle).toHaveFocus();
  expect(toggle).toHaveAttribute('type', 'button');
  await user.keyboard('{Enter}');
  expect(screen.getByRole('button', { name: 'Hide password' })).toBe(toggle);
  expect(password).toHaveAttribute('type', 'text');
  expect(password).toHaveValue('example-password');
  await user.click(toggle);
  expect(password).toHaveAttribute('type', 'password');
  expect(password).toHaveValue('example-password');
  expect(calls).toHaveLength(0);
  expect(navigateAway).not.toHaveBeenCalled();
});

describe('hosted login for Marsad (IMPLEMENTATION_PLAN §6.2)', () => {
  it('sends redirect_uri to the SIS and returns to it with token and state in the fragment', async () => {
    const { calls } = mockApi({
      'POST /auth/login': [
        200,
        { token: 'header.payload.signature', user: { id: 'u1', role: 'student', university_id: 'uni-1' } },
      ],
    });
    renderApp(hostedPath({ redirect_uri: CALLBACK, state: 'n0nce & more/é' }));

    expect(screen.getByText('http://localhost:5174')).toBeInTheDocument();
    await signIn();

    await waitFor(() => expect(navigateAway).toHaveBeenCalledTimes(1));
    expect(calls).toEqual([
      expect.objectContaining({
        method: 'POST',
        path: '/auth/login',
        body: { email: 'sara@uni.example', password: 'correct-password', redirect_uri: CALLBACK },
      }),
    ]);
    // A hosted login never carries a console session token.
    expect(calls[0].headers.Authorization).toBeUndefined();

    const destination = vi.mocked(navigateAway).mock.calls[0][0];
    expect(destination.startsWith(`${CALLBACK}#`)).toBe(true);
    const fragment = new URLSearchParams(new URL(destination).hash.slice(1));
    expect(fragment.get('token')).toBe('header.payload.signature');
    expect(fragment.get('state')).toBe('n0nce & more/é');
    expect(destination).not.toContain('correct-password');
    // The token belongs to Marsad: no SIS console session is created.
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it('does not redirect when the SIS rejects the redirect_uri as not allowlisted', async () => {
    mockApi({
      'POST /auth/login': [
        400,
        { error: { code: 'invalid_redirect_uri', message: 'redirect_uri is not an allowed login redirect' } },
      ],
    });
    renderApp(hostedPath({ redirect_uri: 'https://evil.example/cb', state: 's' }));
    await signIn();

    expect(await screen.findByRole('alert')).toHaveTextContent('not on the allowlist');
    expect(navigateAway).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });

  it('shows invalid credentials and lets the user retry without redirecting', async () => {
    let attempts = 0;
    mockApi({
      'POST /auth/login': () => {
        attempts += 1;
        return attempts === 1
          ? [401, { error: { code: 'invalid_credentials', message: 'Invalid email or password' } }]
          : [200, { token: 't2', user: { id: 'u1', role: 'instructor', university_id: 'uni-1' } }];
      },
    });
    renderApp(hostedPath({ redirect_uri: CALLBACK, state: 's1' }));

    await signIn('charbel@uni.example', 'wrong');
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.');
    expect(navigateAway).not.toHaveBeenCalled();

    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Password'), 'right-password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(navigateAway).toHaveBeenCalledWith(`${CALLBACK}#token=t2&state=s1`));
  });

  it.each([
    [{ redirect_uri: CALLBACK }, 'missing its state value'],
    [{ redirect_uri: 'javascript:alert(document.cookie)', state: 's' }, 'http or https'],
    [{ state: 's' }, 'does not say where to return'],
  ])('refuses a malformed sign-in link %o without showing the form', (params, reason) => {
    const { calls } = mockApi({});
    renderApp(hostedPath(params));
    expect(screen.getByRole('alert')).toHaveTextContent(reason);
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it('always asks for credentials even if a director console session exists', async () => {
    mockApi({ 'GET /auth/me': [200, DIRECTOR_ME] });
    renderApp(hostedPath({ redirect_uri: CALLBACK, state: 's' }), { session: { token: 'console' } });
    expect(await screen.findByLabelText('Password')).toBeInTheDocument();
    expect(navigateAway).not.toHaveBeenCalled();
  });
});

describe('director console login', () => {
  it('signs a director in and opens the console', async () => {
    mockApi({
      'POST /auth/login': [200, { token: 'dir-token', user: { id: 'u-dir', role: 'director', university_id: 'uni-1' } }],
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1': [200, DIRECTOR_ME.university],
      'GET /semesters': [200, []],
    });
    renderApp('/login');
    await signIn('director@uni.example', 'pw');

    expect(await screen.findByRole('heading', { name: 'University' })).toBeInTheDocument();
    expect(JSON.parse(sessionStorage.getItem(SESSION_KEY))).toEqual({ token: 'dir-token' });
    expect(navigateAway).not.toHaveBeenCalled();
  });

  it('refuses instructors and students and stores no session', async () => {
    mockApi({
      'POST /auth/login': [200, { token: 'ins-token', user: { id: 'u1', role: 'instructor', university_id: 'uni-1' } }],
    });
    renderApp('/login');
    await signIn('charbel@uni.example', 'pw');

    expect(await screen.findByRole('alert')).toHaveTextContent('for directors');
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });
});
