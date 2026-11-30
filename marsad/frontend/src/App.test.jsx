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
  it('offers one sign-in form with one Login button and a password visibility toggle', () => {
    mockApi({});
    renderApp('/');
    const form = within(screen.getByRole('form', { name: 'Sign in' }));
    expect(form.getAllByRole('button')).toEqual([
      form.getByRole('button', { name: 'Show password' }),
      form.getByRole('button', { name: 'Login' }),
    ]);
  });

  it('shows the Marsad logo and says what to do', () => {
    mockApi({});
    renderApp('/');
    const logo = screen.getByRole('img', { name: 'Marsad' });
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
    expect(screen.getByRole('button', { name: `Switch to ${before} mode` })).toBeInTheDocument();
  });

  it('sends an old admin sign-in bookmark to the same frame and the one form', async () => {
    mockApi({});
    renderApp('/admin/login');
    expect(screen.getByRole('img', { name: 'Marsad' })).toBeInTheDocument();
    expect(screen.getByRole('form', { name: 'Sign in' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Login' })).toBeInTheDocument();
  });

  it('never sends the browser to the SIS: signing in is a request from this page', async () => {
    const { calls } = mockApi({});
    const assign = vi.fn();
    vi.spyOn(window, 'location', 'get').mockReturnValue({
      ...window.location,
      origin: 'http://localhost:5174',
      assign,
    });
    renderApp('/');
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Username or email'), 'i1@u1.example');
    await user.type(screen.getByLabelText('Password'), 'not-a-real-password{Enter}');

    await waitFor(() => expect(calls.some((c) => c.path === '/api/auth/login')).toBe(true));
    expect(assign).not.toHaveBeenCalled();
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
    expect(screen.getByText('Marsad v0.1.0')).toBeInTheDocument();
  });

  it('sends anonymous visitors back to the home page', () => {
    mockApi({});
    renderApp('/dashboard');
    expect(screen.getByRole('button', { name: 'Login' })).toBeInTheDocument();
  });

  it('signs out when the API rejects the session', async () => {
    mockApi({ 'GET /api/me': [401, { error: { code: 'invalid_token', message: 'Invalid' } }] });
    renderApp('/dashboard', { session: sisSession });
    expect(await screen.findByRole('button', { name: 'Login' })).toBeInTheDocument();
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
  it('an old callback address stores no session, whatever its fragment says', async () => {
    mockApi(baseRoutes);
    window.location.hash = '#token=abc&state=forged';
    renderApp('/auth/callback');
    expect(await screen.findByRole('form', { name: 'Sign in' })).toBeInTheDocument();
    expect(sessionStorage.getItem(SESSION_KEY)).toBeNull();
    window.location.hash = '';
  });
});

describe('platform admin console', () => {
  it('has its own two pages, none of the university nav, and it can onboard a university', async () => {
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
    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect(within(nav).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Universities',
      'Settings',
    ]);
    expect(screen.getByRole('img', { name: 'Marsad' })).toBeInTheDocument();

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

    expect(await screen.findByRole('heading', { name: /Dr\. Charbel Fakhri\.$/ })).toBeInTheDocument();
    const card = (await screen.findByText(/CSIS222 — Data Structures/)).closest('.card');
    expect(card).toHaveTextContent('08:00–09:30');
    expect(card).toHaveTextContent('Sections A, B');
    expect(card).toHaveTextContent('B201, B202');
    expect(card).toHaveTextContent('In progress');
    expect(card).toHaveTextContent('ends in 1 h 15 min');
    expect(within(card).getByRole('link', { name: 'Take attendance' })).toHaveAttribute(
      'href',
      '/attendance',
    );
    expect(screen.getByText(/^Today · .*21/)).toBeInTheDocument();
  });

  // Since 2026-11-28 (team decision) an empty day says so, with somewhere to go next, instead of
  // leaving the page blank. It still lists no session and invents none.
  it('says plainly when nothing is scheduled today, and offers the next places to go', async () => {
    mockApi(baseRoutes);
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('heading', { name: /Good (morning|afternoon|evening)/ });
    const empty = await screen.findByRole('region', { name: 'Nothing scheduled today' });
    expect(empty).toHaveTextContent('No classes scheduled today');
    expect(within(empty).getByRole('link', { name: 'Attendance' })).toHaveAttribute('href', '/attendance');
    expect(within(empty).getByRole('link', { name: 'Reports' })).toHaveAttribute('href', '/reports');
    expect(screen.queryByRole('region', { name: 'Today' })).not.toBeInTheDocument();
    expect(document.querySelectorAll('main .card')).toHaveLength(0);
  });

  // QA B8: a meeting whose attendance is finalized is never offered again; its register is.
  it('shows a finalized meeting as finalized instead of offering to take attendance', async () => {
    const finalized = { ...SESSION, attendance: { session_id: 'att-1', status: 'finalized' } };
    mockApi({
      ...baseRoutes,
      'GET /api/dashboard/today': [
        200,
        { date: '2026-09-21', timezone: 'Asia/Beirut', now: '2026-09-21T05:15:00Z', sessions: [finalized] },
      ],
    });
    renderApp('/dashboard', { session: sisSession });
    const card = (await screen.findByText(/CSIS222 — Data Structures/)).closest('.card');
    expect(within(card).queryByRole('link', { name: 'Take attendance' })).not.toBeInTheDocument();
    expect(card).toHaveTextContent('Attendance finalized');
    expect(within(card).getByRole('link', { name: 'View attendance' })).toHaveAttribute(
      'href',
      '/reports/sessions/att-1',
    );
  });

  it('tags an extra session and flags a start that is minutes away', async () => {
    const soon = {
      ...SESSION,
      key: 'adhoc:1',
      source: 'adhoc',
      state: 'upcoming',
      starts_at: '2026-09-21T05:18:00Z',
      ends_at: '2026-09-21T06:00:00Z',
    };
    mockApi({
      ...baseRoutes,
      'GET /api/dashboard/today': [
        200,
        { date: '2026-09-21', timezone: 'Asia/Beirut', now: '2026-09-21T05:15:00Z', sessions: [soon] },
      ],
    });
    renderApp('/dashboard', { session: sisSession });
    const card = (await screen.findByText(/CSIS222 — Data Structures/)).closest('.card');
    expect(card).toHaveTextContent('Upcoming');
    expect(within(card).getByText('Extra session')).toHaveClass('pill', 'info');
    expect(within(card).getByText('starts in 3 min')).toHaveClass('urgent');
    expect(within(card).queryByRole('link', { name: 'Take attendance' })).not.toBeInTheDocument();
  });
});
