import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import {
  BRANDING,
  INSTRUCTOR_ME,
  SESSION,
  SESSION_KEY,
  adminSession,
  mockApi,
  renderApp,
  sisSession,
} from './test/utils.jsx';

const baseRoutes = {
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/dashboard/today': [200, { date: '2026-09-21', timezone: 'Asia/Beirut', now: '2026-09-21T05:15:00Z', sessions: [] }],
};

describe('home page', () => {
  it('offers exactly the two logins from the spec', () => {
    mockApi({});
    renderApp('/');
    // The theme switch is a control, not a way to sign in: spec 4.1.2's "exactly two buttons"
    // is about the entry points, so anything else here has to be that switch and nothing more.
    const buttons = screen
      .getAllByRole('button')
      .filter((b) => !/^Switch to (light|dark) mode$/.test(b.getAttribute('aria-label') ?? ''))
      .map((b) => b.textContent);
    expect(buttons).toEqual(['Login with SIS', 'Login as Admin']);
  });

  it('shows the Mrsad logo and says what to do', () => {
    mockApi({});
    renderApp('/');
    const logo = screen.getByRole('img', { name: 'Mrsad' });
    expect(logo).toHaveAttribute('src', '/images/logo.png');
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(screen.getByText(/Sign in with your university account/)).toBeInTheDocument();
  });

  it('lets someone switch theme before signing in', async () => {
    mockApi({});
    renderApp('/');
    const user = userEvent.setup();
    const before = document.documentElement.dataset.theme;
    const other = before === 'dark' ? 'light' : 'dark';

    await user.click(screen.getByRole('button', { name: `Switch to ${other} mode` }));
    expect(document.documentElement.dataset.theme).toBe(other);
    // ...and the switch now offers the way back.
    expect(screen.getByRole('button', { name: `Switch to ${before} mode` })).toBeInTheDocument();
  });

  it('gives the admin sign-in the same frame, still with only its own form', async () => {
    mockApi({});
    renderApp('/admin/login');
    expect(screen.getByRole('img', { name: 'Mrsad' })).toBeInTheDocument();
    expect(screen.getByRole('form', { name: 'Admin sign in' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument();
  });

  it('sends the browser to the SIS hosted login with redirect_uri and state', async () => {
    mockApi({});
    const assign = vi.fn();
    vi.spyOn(window, 'location', 'get').mockReturnValue({
      ...window.location,
      origin: 'http://localhost:5174',
      assign,
    });
    renderApp('/');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Login with SIS' }));

    const url = new URL(assign.mock.calls[0][0]);
    expect(`${url.origin}${url.pathname}`).toBe('http://localhost:5173/login');
    expect(url.searchParams.get('redirect_uri')).toBe('http://localhost:5174/auth/callback');
    expect(url.searchParams.get('state')).toBeTruthy();
  });
});

describe('shell', () => {
  it('shows the five nav items, the SIS-sourced logo, and a footer', async () => {
    mockApi(baseRoutes);
    renderApp('/dashboard', { session: sisSession });

    const nav = await screen.findByRole('navigation', { name: 'Main' });
    expect([...nav.querySelectorAll('a')].map((a) => a.textContent)).toEqual([
      'Dashboard',
      'Attendance',
      'Proctoring',
      'Reports',
      'Help',
    ]);
    const logo = await screen.findByAltText('Demo University logo');
    expect(logo).toHaveAttribute('src', BRANDING.logo_url);
    expect(screen.getByText('Mrsad v0.1.0')).toBeInTheDocument();
  });

  it('sends anonymous visitors back to the home page', () => {
    mockApi({});
    renderApp('/dashboard');
    expect(screen.getByRole('button', { name: 'Login with SIS' })).toBeInTheDocument();
  });

  it('signs out when the API rejects the session', async () => {
    mockApi({ 'GET /api/me': [401, { error: { code: 'invalid_token', message: 'Invalid' } }] });
    renderApp('/dashboard', { session: sisSession });
    expect(await screen.findByRole('button', { name: 'Login with SIS' })).toBeInTheDocument();
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it('toggles between light and dark', async () => {
    mockApi(baseRoutes);
    renderApp('/dashboard', { session: sisSession });
    const toggle = await screen.findByRole('button', { name: /Switch to (dark|light) mode/ });
    const before = document.documentElement.dataset.theme;
    await userEvent.setup().click(toggle);
    await waitFor(() => expect(document.documentElement.dataset.theme).not.toBe(before));
  });
});

describe('auth callback', () => {
  it('rejects a callback whose state does not match and does not store a session', async () => {
    mockApi(baseRoutes);
    window.location.hash = '#token=abc&state=forged';
    renderApp('/auth/callback');
    expect(await screen.findByRole('alert')).toHaveTextContent('did not start in this tab');
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
    window.location.hash = '';
  });
});

describe('platform admin console', () => {
  it('is a separate surface: no university nav, and it can onboard a university', async () => {
    const universities = [];
    const { calls } = mockApi({
      'GET /api/admin/universities': () => [200, universities],
      'POST /api/admin/universities': ({ body }) => {
        universities.push({
          id: 'u-1',
          sis_university_id: body.sis_university_id,
          name: 'Demo University',
          timezone: body.timezone,
          is_active: true,
          created_at: '2026-09-17T00:00:00Z',
          last_sync_attempt_at: '2026-09-17T00:00:00Z',
          last_synced_at: '2026-09-17T00:00:00Z',
          last_sync_status: 'ok',
          last_sync_error: null,
        });
        return [201, { university: universities[0], sync: { status: 'ok' } }];
      },
    });
    renderApp('/admin', { session: adminSession });

    expect(await screen.findByRole('heading', { name: 'Universities' })).toBeInTheDocument();
    expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument();
    expect(screen.getByText('Mrsad · Platform administration')).toBeInTheDocument();

    const user = userEvent.setup();
    const form = screen.getByRole('form', { name: 'Onboard university' });
    await user.type(within(form).getByLabelText('SIS university id'), 'U1');
    await user.click(within(form).getByRole('button', { name: 'Onboard and sync' }));

    expect(await screen.findByText('U1')).toBeInTheDocument();
    expect(calls.find((c) => c.method === 'POST').body).toEqual({
      sis_university_id: 'U1',
      timezone: 'Asia/Beirut',
    });
    expect(calls.find((c) => c.method === 'POST').headers.Authorization).toBe('Bearer admin-token');
  });

  it('keeps an admin session out of the university app', async () => {
    mockApi({ 'GET /api/admin/universities': [200, []] });
    renderApp('/dashboard', { session: adminSession });
    expect(await screen.findByRole('heading', { name: 'Universities' })).toBeInTheDocument();
  });
});

describe('every nav destination is built', () => {
  it('reports is a real page now, not a placeholder', async () => {
    mockApi({ ...baseRoutes, 'GET /api/reports/history': [200, { semesters: [] }] });
    renderApp('/reports', { session: sisSession });
    expect(await screen.findByRole('heading', { name: 'Reports' })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/is not available yet/);
  });
});

describe('dashboard', () => {
  it('greets the user and lists today’s sessions', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/dashboard/today': [
        200,
        { date: '2026-09-21', timezone: 'Asia/Beirut', now: '2026-09-21T05:15:00Z', sessions: [SESSION] },
      ],
    });
    renderApp('/dashboard', { session: sisSession });

    expect(await screen.findByRole('heading', { name: /Dr\. Ahmad Khalil\.$/ })).toBeInTheDocument();
    const card = (await screen.findByText(/CSIS222 — Data Structures/)).closest('.card');
    expect(card).toHaveTextContent('08:00–09:30');
    expect(card).toHaveTextContent('Sections A, B');
    expect(card).toHaveTextContent('B201, B202');
    expect(card).toHaveTextContent('In progress');
  });

  it('is genuinely empty on a day with nothing scheduled', async () => {
    mockApi(baseRoutes);
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('heading', { name: /Good (morning|afternoon|evening)/ });
    // No "Today" heading, no placeholder card, nothing implying something is missing.
    expect(screen.queryByRole('region', { name: 'Today' })).not.toBeInTheDocument();
    expect(document.querySelectorAll('main .card')).toHaveLength(0);
    expect(screen.queryByText(/no sessions|nothing scheduled|empty/i)).not.toBeInTheDocument();
  });
});
