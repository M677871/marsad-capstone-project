import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { SESSION_KEY, adminSession, mockApi, renderApp } from '../../../test/utils.jsx';

const ME = {
  id: 'a-1',
  email: 'dana@mrsad.example',
  display_name: 'Dana Admin',
  kind: 'administrator',
  added_by: null,
  created_at: '2026-09-17T00:00:00Z',
  last_login_at: '2026-11-28T09:00:00Z',
  password_changed_at: null,
  is_you: true,
};

const PARTNER = {
  id: 'a-2',
  email: 'rana@agency.example',
  display_name: 'Rana Partner',
  kind: 'partner',
  added_by: 'Dana Admin',
  created_at: '2026-11-20T00:00:00Z',
  last_login_at: null,
  password_changed_at: null,
  is_you: false,
};

const routes = (extra = {}) => ({
  'GET /api/admin/account': [200, ME],
  'GET /api/admin/accounts': [200, [ME, PARTNER]],
  ...extra,
});

describe('admin settings', () => {
  it('lists every account, marks yours, and offers no way to change anyone else', async () => {
    mockApi(routes());
    renderApp('/admin/settings', { session: adminSession });

    const table = await screen.findByRole('table', { name: 'Accounts' });
    const [mine, theirs] = within(table).getAllByRole('row').slice(1);
    expect(mine).toHaveTextContent('Dana Admin');
    expect(mine).toHaveTextContent('You');
    expect(mine).toHaveTextContent('Administrator');
    expect(theirs).toHaveTextContent('Rana Partner');
    expect(theirs).toHaveTextContent('Partner');
    expect(theirs).toHaveTextContent('Dana Admin');
    expect(within(table).queryAllByRole('button')).toHaveLength(0);
    expect(screen.getByText(/nobody can change or remove someone else/)).toBeInTheDocument();
  });

  it('adds a partner and refreshes the list', async () => {
    const accounts = [ME];
    const { calls } = mockApi(
      routes({
        'GET /api/admin/accounts': () => [200, accounts],
        'POST /api/admin/accounts': ({ body }) => {
          accounts.push({ ...PARTNER, email: body.email, display_name: body.display_name });
          return [201, accounts.at(-1)];
        },
      }),
    );
    renderApp('/admin/settings', { session: adminSession });
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Add a partner' });
    await user.type(within(form).getByLabelText('Name'), ' Rana Partner ');
    await user.type(within(form).getByLabelText('Email'), 'rana@agency.example');
    await user.type(within(form).getByLabelText('First password'), 'a-long-first-passphrase');
    await user.click(within(form).getByRole('button', { name: 'Add partner' }));

    expect(await screen.findByText('Rana Partner can now sign in as a partner.')).toBeInTheDocument();
    expect(calls.find((call) => call.method === 'POST').body).toEqual({
      display_name: 'Rana Partner',
      email: 'rana@agency.example',
      password: 'a-long-first-passphrase',
    });
    expect(within(form).getByLabelText('First password')).toHaveValue('');
    const table = screen.getByRole('table', { name: 'Accounts' });
    await waitFor(() => expect(within(table).getAllByRole('row')).toHaveLength(3));
  });

  it('asks for your password only when you change your email', async () => {
    const { calls } = mockApi(
      routes({
        'PATCH /api/admin/account': ({ body }) => [200, { ...ME, ...body, current_password: undefined }],
      }),
    );
    renderApp('/admin/settings', { session: adminSession });
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Your account' });
    expect(within(form).queryByLabelText('Current password')).not.toBeInTheDocument();

    const email = within(form).getByLabelText('Email');
    await user.clear(email);
    await user.type(email, 'dana@new.example');
    await user.type(within(form).getByLabelText('Current password'), 'my-current-password');
    await user.click(within(form).getByRole('button', { name: 'Save changes' }));

    expect(await within(form).findByText('Saved.')).toBeInTheDocument();
    expect(calls.find((call) => call.method === 'PATCH').body).toEqual({
      email: 'dana@new.example',
      current_password: 'my-current-password',
    });
  });

  it('changes the password and carries on with the fresh session token', async () => {
    const { calls } = mockApi(
      routes({
        'POST /api/admin/account/password': [
          200,
          { access_token: 'fresh-token', token_type: 'bearer', expires_in: 28800 },
        ],
      }),
    );
    renderApp('/admin/settings', { session: adminSession });
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Change password' });
    await user.type(within(form).getByLabelText('Current password'), 'old-password-here');
    await user.type(within(form).getByLabelText('New password'), 'a-brand-new-passphrase');
    await user.type(within(form).getByLabelText('Repeat new password'), 'a-brand-new-passphrase-x');
    expect(within(form).getByText('The two passwords are different.')).toBeInTheDocument();
    expect(within(form).getByRole('button', { name: 'Change password' })).toBeDisabled();

    await user.type(within(form).getByLabelText('Repeat new password'), '{Backspace}{Backspace}');
    await user.click(within(form).getByRole('button', { name: 'Change password' }));

    expect(await within(form).findByText(/Password changed/)).toBeInTheDocument();
    expect(calls.find((call) => call.method === 'POST').body).toEqual({
      current_password: 'old-password-here',
      new_password: 'a-brand-new-passphrase',
    });
    expect(JSON.parse(sessionStorage.getItem(SESSION_KEY))).toEqual({ kind: 'admin', token: 'fresh-token' });
    await waitFor(() =>
      expect(calls.at(-1).headers.Authorization).toBe('Bearer fresh-token'),
    );
  });

  it('tells a partner still on their first password to change it', async () => {
    mockApi(routes({ 'GET /api/admin/account': [200, { ...PARTNER, is_you: true }], 'GET /api/admin/universities': [200, []] }));
    renderApp('/admin', { session: adminSession });
    expect(await screen.findByText(/Your password was chosen by Dana Admin/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Change it in Settings' })).toHaveAttribute('href', '/admin/settings');
  });
});
