import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { BRANDING, INSTRUCTOR_ME, SESSION_KEY, mockApi, renderApp } from '../../test/utils.jsx';

const PASSWORD = `pw-${Math.random().toString(36).slice(2)}`;
const SIGNED_IN = {
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/dashboard/today': [
    200,
    { date: '2026-09-21', timezone: 'Asia/Beirut', now: '2026-09-21T05:15:00Z', sessions: [] },
  ],
};
const REFUSED = [401, { error: { code: 'invalid_credentials', message: 'Incorrect username, email or password.' } }];

async function fillAndSend(user, identifier = 'i1@u1.example', password = PASSWORD) {
  await user.type(screen.getByLabelText('Username or email'), identifier);
  await user.type(screen.getByLabelText('Password'), `${password}{Enter}`);
}

function storedValues() {
  return [...Object.values(sessionStorage), ...Object.values(localStorage)].join('\n');
}

describe('the one sign-in page', () => {
  it('shows one sign-in form with the existing credential fields', () => {
    mockApi({});
    renderApp('/');
    expect(screen.getByRole('img', { name: 'Marsad' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Attendance & exam proctoring');
    expect(screen.getByText(/Sign in with your university account/)).toBeInTheDocument();
    const form = screen.getByRole('form', { name: 'Sign in' });
    const identifier = screen.getByLabelText('Username or email');
    const password = screen.getByLabelText('Password');
    expect(identifier).toHaveAttribute('autocomplete', 'username');
    expect(password).toHaveAttribute('type', 'password');
    expect(password).toHaveAttribute('autocomplete', 'current-password');
    expect(identifier).toHaveFocus();
    expect(form).toContainElement(screen.getByRole('button', { name: 'Login' }));
    expect(screen.queryByRole('button', { name: 'Login with SIS' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Login as Admin' })).toBeNull();
    expect(screen.queryByText(/remember me|forgot/i)).toBeNull();
  });

  it('shows and hides the same password with the keyboard without signing in', async () => {
    const { calls } = mockApi({ 'POST /api/auth/login': REFUSED });
    renderApp('/');
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Username or email'), 'i1@u1.example');
    const password = screen.getByLabelText('Password');
    await user.type(password, PASSWORD);
    await user.tab();
    const toggle = screen.getByRole('button', { name: 'Show password' });
    expect(toggle).toHaveFocus();
    expect(toggle).toHaveAttribute('type', 'button');
    await user.keyboard('{Enter}');
    expect(screen.getByRole('button', { name: 'Hide password' })).toBe(toggle);
    expect(password).toHaveAttribute('type', 'text');
    expect(password).toHaveValue(PASSWORD);
    await user.keyboard(' ');
    expect(password).toHaveAttribute('type', 'password');
    expect(password).toHaveValue(PASSWORD);
    expect(calls).toHaveLength(0);

    await user.tab();
    await user.keyboard('{Enter}');
    await screen.findByText('Incorrect username, email or password.');
    expect(calls).toEqual([
      expect.objectContaining({ method: 'POST', body: { identifier: 'i1@u1.example', password: PASSWORD } }),
    ]);
  });

  it('sends the identifier and password to the API on Enter, and never leaves the page', async () => {
    const { calls } = mockApi({
      ...SIGNED_IN,
      'POST /api/auth/login': [200, { kind: 'sis', access_token: 'sis-token', token_type: 'bearer', expires_in: 3600 }],
    });
    const assign = vi.fn();
    vi.spyOn(window, 'location', 'get').mockReturnValue({ ...window.location, assign });
    renderApp('/');
    await fillAndSend(userEvent.setup());
    await screen.findByRole('navigation', { name: 'Main' });
    const login = calls.find((call) => call.path === '/api/auth/login');
    expect(login.method).toBe('POST');
    expect(login.body).toEqual({ identifier: 'i1@u1.example', password: PASSWORD });
    expect(login.search).toBe('');
    expect(assign).not.toHaveBeenCalled();
  });

  it('keeps the session exactly as before and lands a university user on the dashboard', async () => {
    mockApi({
      ...SIGNED_IN,
      'POST /api/auth/login': [200, { kind: 'sis', access_token: 'sis-token', token_type: 'bearer', expires_in: 3600 }],
    });
    renderApp('/');
    await fillAndSend(userEvent.setup());
    await screen.findByRole('navigation', { name: 'Main' });
    expect(JSON.parse(sessionStorage.getItem(SESSION_KEY))).toEqual({ kind: 'sis', token: 'sis-token' });
    expect(Object.keys(sessionStorage)).toEqual([SESSION_KEY]);
    expect(storedValues()).not.toContain(PASSWORD);
  });

  it('lands a Platform Admin on the admin console', async () => {
    mockApi({
      'POST /api/auth/login': [200, { kind: 'admin', access_token: 'admin-token', token_type: 'bearer', expires_in: 3600 }],
      'GET /api/admin/universities': [200, []],
    });
    renderApp('/');
    await fillAndSend(userEvent.setup(), 'admin@mrsad.example');
    expect(await screen.findByRole('heading', { name: 'Universities' })).toBeInTheDocument();
    expect(JSON.parse(sessionStorage.getItem(SESSION_KEY))).toEqual({ kind: 'admin', token: 'admin-token' });
  });

  it('shows the one generic message under the form, clears the password, stores nothing', async () => {
    mockApi({ 'POST /api/auth/login': REFUSED });
    renderApp('/');
    await fillAndSend(userEvent.setup());
    expect(await screen.findByText('Incorrect username, email or password.')).toBeInTheDocument();
    expect(screen.getByLabelText('Password')).toHaveValue('');
    expect(screen.getByLabelText('Username or email')).toHaveValue('i1@u1.example');
    expect(screen.getByRole('button', { name: 'Login' })).toBeEnabled();
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
    expect(storedValues()).not.toContain(PASSWORD);
  });

  it('disables the button and says so while the request runs, with the password already cleared', async () => {
    let answer;
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      () =>
        new Promise((resolve) => {
          answer = resolve;
        }),
    );
    renderApp('/');
    await fillAndSend(userEvent.setup());
    const busy = await screen.findByRole('button', { name: 'Signing in…' });
    expect(busy).toBeDisabled();
    expect(screen.getByLabelText('Password')).toHaveValue('');
    answer(new Response(JSON.stringify(REFUSED[1]), { status: 401, headers: { 'Content-Type': 'application/json' } }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Login' })).toBeEnabled());
  });

  it('never writes the password to the console', async () => {
    mockApi({ 'POST /api/auth/login': REFUSED });
    const logged = ['log', 'info', 'warn', 'error', 'debug'].map((level) => vi.spyOn(console, level));
    renderApp('/');
    await fillAndSend(userEvent.setup());
    await screen.findByText('Incorrect username, email or password.');
    for (const spy of logged) {
      for (const args of spy.mock.calls) expect(JSON.stringify(args)).not.toContain(PASSWORD);
    }
  });
});

describe('old sign-in addresses', () => {
  it('an old /admin/login bookmark lands on the one sign-in form', () => {
    mockApi({});
    renderApp('/admin/login');
    expect(screen.getByRole('form', { name: 'Sign in' })).toBeInTheDocument();
    expect(screen.queryByRole('form', { name: 'Admin sign in' })).toBeNull();
  });

  it('an old SIS callback address signs nobody in, whatever its fragment says', () => {
    mockApi({});
    window.location.hash = '#token=forged.token.value&state=anything';
    renderApp('/auth/callback');
    expect(screen.getByRole('form', { name: 'Sign in' })).toBeInTheDocument();
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
    window.location.hash = '';
  });
});
