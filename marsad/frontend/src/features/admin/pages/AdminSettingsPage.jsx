import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useId, useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import {
  Card,
  EmptyState,
  ErrorMessage,
  Loading,
  Note,
  PageHeader,
  ScrollRegion,
  SectionLabel,
  StatusBadge,
} from '../../../shared/ui/Pieces.jsx';
import {
  ACCOUNTS_KEY,
  MY_ACCOUNT_KEY,
  addPartner,
  changeMyPassword,
  updateMyAccount,
  useAccounts,
  useMyAccount,
} from '../services/admin.service.js';
import { accountsUnavailable } from '../utils/account-errors.js';

// The same rule the API applies (app/features/admin/validators): checked here only to say so early.
const MIN_PASSWORD = 12;
const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—');
const KIND = { administrator: 'Administrator', partner: 'Partner' };

function KindBadge({ kind }) {
  return (
    <StatusBadge severity={kind === 'partner' ? 'info' : 'neutral'} icon={false}>
      {KIND[kind] ?? kind}
    </StatusBadge>
  );
}

export default function AdminSettings() {
  const { status } = useAuth();
  const enabled = status === 'admin';
  const account = useMyAccount(enabled);
  const accounts = useAccounts(enabled);

  return (
    <>
      <PageHeader
        title="Settings"
        subtitle="Your own account, and everyone who can sign in to this console."
      />

      <section aria-label="Your account" className="settings-grid">
        {account.isLoading ? (
          <Loading shape="cards" rows={2}>
            Loading your account…
          </Loading>
        ) : account.error ? (
          <ErrorMessage error={accountsUnavailable(account.error)} />
        ) : (
          <>
            <ProfileCard account={account.data} />
            <PasswordCard />
          </>
        )}
      </section>

      <section aria-labelledby="accounts-label">
        <div className="label-row">
          <SectionLabel>
            <span id="accounts-label">
              Accounts{accounts.data?.length ? ` · ${accounts.data.length}` : ''}
            </span>
          </SectionLabel>
        </div>
        <Note>
          Partners have the same access as administrators. Each person manages only their own
          account: nobody can change or remove someone else&apos;s.
        </Note>
        {/* The same missing-route message once is enough. */}
        {!(accounts.error?.status === 404 && account.error?.status === 404) && (
          <ErrorMessage error={accountsUnavailable(accounts.error)} />
        )}
        {accounts.isLoading && <Loading shape="table" rows={3}>Loading accounts…</Loading>}
        {accounts.data?.length === 0 && <EmptyState compact title="No accounts yet." />}
        {accounts.data?.length > 0 && (
          <ScrollRegion label="Accounts">
            <table className="data" aria-label="Accounts">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Email</th>
                  <th scope="col">Role</th>
                  <th scope="col">Added by</th>
                  <th scope="col">Last sign-in</th>
                </tr>
              </thead>
              <tbody>
                {accounts.data.map((row) => (
                  <tr key={row.id} className={row.is_you ? 'row-you' : undefined}>
                    <td className="strong-cell">
                      {row.display_name ?? <span className="meta">No name set</span>}
                      {row.is_you && (
                        <>
                          {' '}
                          <StatusBadge severity="success" icon={false}>
                            You
                          </StatusBadge>
                        </>
                      )}
                    </td>
                    <td>{row.email}</td>
                    <td>
                      <KindBadge kind={row.kind} />
                    </td>
                    <td>{row.added_by ?? <span className="meta">—</span>}</td>
                    <td>{when(row.last_login_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollRegion>
        )}
      </section>

      <AddPartnerCard />
    </>
  );
}

function ProfileCard({ account }) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    display_name: account.display_name ?? '',
    email: account.email,
    current_password: '',
  });
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);
  const passwordId = useId();

  const emailChanged = form.email.trim().toLowerCase() !== account.email;
  const nameChanged = form.display_name.trim() !== (account.display_name ?? '');

  const save = useMutation({
    mutationFn: (body) => updateMyAccount(request, body),
    onSuccess: (updated) => {
      setError(null);
      setSaved(true);
      setForm({ display_name: updated.display_name ?? '', email: updated.email, current_password: '' });
      queryClient.setQueryData(MY_ACCOUNT_KEY, updated);
      queryClient.invalidateQueries({ queryKey: ACCOUNTS_KEY });
    },
    onError: (cause) => {
      setSaved(false);
      setError(cause);
      setForm((current) => ({ ...current, current_password: '' }));
    },
  });

  const field = (name) => ({
    value: form[name],
    onChange: (event) => {
      setSaved(false);
      setForm({ ...form, [name]: event.target.value });
    },
  });

  return (
    <Card className="settings-card">
      <div className="settings-card-head">
        <SectionLabel>Your account</SectionLabel>
        <KindBadge kind={account.kind} />
      </div>
      <dl className="account-facts">
        <div>
          <dt>Added by</dt>
          <dd>{account.added_by ?? 'Created from the command line'}</dd>
        </div>
        <div>
          <dt>Last sign-in</dt>
          <dd>{when(account.last_login_at)}</dd>
        </div>
      </dl>
      <form
        className="settings-form"
        aria-label="Your account"
        onSubmit={(event) => {
          event.preventDefault();
          const body = {};
          if (nameChanged) body.display_name = form.display_name.trim();
          if (emailChanged) {
            body.email = form.email.trim();
            body.current_password = form.current_password;
          }
          save.mutate(body);
        }}
      >
        <label>
          Name
          <input autoComplete="name" maxLength={120} placeholder="How others see you" {...field('display_name')} />
        </label>
        <label>
          Email
          <input type="email" required autoComplete="email" spellCheck={false} {...field('email')} />
        </label>
        {emailChanged && (
          <div className="field">
            <label>
              Current password
              <input
                type="password"
                required
                autoComplete="current-password"
                aria-describedby={passwordId}
                {...field('current_password')}
              />
            </label>
            <span id={passwordId} className="field-hint">
              Your email is how you sign in, so changing it needs your password.
            </span>
          </div>
        )}
        <ErrorMessage error={error} />
        {saved && (
          <p role="status" className="success">
            Saved.
          </p>
        )}
        <div className="form-actions">
          <button
            type="submit"
            className="primary"
            disabled={save.isPending || (!nameChanged && !emailChanged)}
            aria-busy={save.isPending}
          >
            {save.isPending ? 'Saving…' : 'Save changes'}
          </button>
        </div>
      </form>
    </Card>
  );
}

function PasswordCard() {
  const { request, renewToken } = useAuth();
  const queryClient = useQueryClient();
  const empty = { current_password: '', new_password: '', repeat: '' };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState(null);
  const [changed, setChanged] = useState(false);
  const hintId = useId();
  const mismatchId = useId();

  const mismatch = form.repeat !== '' && form.repeat !== form.new_password;
  const tooShort = form.new_password !== '' && form.new_password.length < MIN_PASSWORD;

  const change = useMutation({
    mutationFn: (body) => changeMyPassword(request, body),
    onSuccess: (result) => {
      renewToken(result.access_token);
      setError(null);
      setChanged(true);
      setForm(empty);
      queryClient.invalidateQueries({ queryKey: MY_ACCOUNT_KEY });
    },
    onError: (cause) => {
      setChanged(false);
      setError(cause);
      setForm((current) => ({ ...current, current_password: '' }));
    },
  });

  const field = (name) => ({
    value: form[name],
    onChange: (event) => {
      setChanged(false);
      setForm({ ...form, [name]: event.target.value });
    },
  });

  return (
    <Card className="settings-card">
      <div className="settings-card-head">
        <SectionLabel>Password</SectionLabel>
      </div>
      <form
        className="settings-form"
        aria-label="Change password"
        onSubmit={(event) => {
          event.preventDefault();
          if (mismatch || tooShort) return;
          change.mutate({ current_password: form.current_password, new_password: form.new_password });
        }}
      >
        <label>
          Current password
          <input type="password" required autoComplete="current-password" {...field('current_password')} />
        </label>
        <div className="field">
          <label>
            New password
            <input
              type="password"
              required
              minLength={MIN_PASSWORD}
              autoComplete="new-password"
              aria-invalid={tooShort || undefined}
              aria-describedby={hintId}
              {...field('new_password')}
            />
          </label>
          <span id={hintId} className="field-hint">
            At least {MIN_PASSWORD} characters.
          </span>
        </div>
        <div className="field">
          <label>
            Repeat new password
            <input
              type="password"
              required
              autoComplete="new-password"
              aria-invalid={mismatch || undefined}
              aria-describedby={mismatch ? mismatchId : undefined}
              {...field('repeat')}
            />
          </label>
          {mismatch && (
            <span id={mismatchId} className="field-error">
              The two passwords are different.
            </span>
          )}
        </div>
        <ErrorMessage error={error} />
        {changed && (
          <p role="status" className="success">
            Password changed. Any other session signed in to this account has been signed out.
          </p>
        )}
        <div className="form-actions">
          <button
            type="submit"
            className="primary"
            disabled={change.isPending || mismatch || tooShort}
            aria-busy={change.isPending}
          >
            {change.isPending ? 'Changing…' : 'Change password'}
          </button>
        </div>
      </form>
    </Card>
  );
}

function AddPartnerCard() {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const empty = { display_name: '', email: '', password: '' };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState(null);
  const [added, setAdded] = useState(null);
  const hintId = useId();

  const add = useMutation({
    mutationFn: (body) => addPartner(request, body),
    onSuccess: (partner) => {
      setError(null);
      setAdded(partner);
      setForm(empty);
      queryClient.invalidateQueries({ queryKey: ACCOUNTS_KEY });
    },
    onError: (cause) => {
      setAdded(null);
      setError(cause);
    },
  });

  const field = (name) => ({
    value: form[name],
    onChange: (event) => {
      setAdded(null);
      setForm({ ...form, [name]: event.target.value });
    },
  });

  return (
    <Card className="settings-card" aria-labelledby="add-partner-label">
      <div className="settings-card-head">
        <SectionLabel>
          <span id="add-partner-label">Add a partner</span>
        </SectionLabel>
      </div>
      <p className="meta settings-intro">
        A partner signs in on the same page and can do everything you can here: onboard and sync
        universities, and add partners. Give them their first password through a channel you
        trust; Marsad asks them to change it.
      </p>
      <form
        className="stack partner-form"
        aria-label="Add a partner"
        onSubmit={(event) => {
          event.preventDefault();
          add.mutate({
            display_name: form.display_name.trim(),
            email: form.email.trim(),
            password: form.password,
          });
        }}
      >
        <label>
          Name
          <input required maxLength={120} autoComplete="off" {...field('display_name')} />
        </label>
        <label>
          Email
          <input type="email" required autoComplete="off" spellCheck={false} {...field('email')} />
        </label>
        <div className="field">
          <label>
            First password
            <input
              type="password"
              required
              minLength={MIN_PASSWORD}
              autoComplete="new-password"
              aria-describedby={hintId}
              {...field('password')}
            />
          </label>
          <span id={hintId} className="field-hint">
            At least {MIN_PASSWORD} characters.
          </span>
        </div>
        <button type="submit" className="primary" disabled={add.isPending} aria-busy={add.isPending}>
          {add.isPending ? 'Adding…' : 'Add partner'}
        </button>
      </form>
      <ErrorMessage error={accountsUnavailable(error)} />
      {added && (
        <p role="status" className="success">
          {added.display_name ?? added.email} can now sign in as a partner.
        </p>
      )}
    </Card>
  );
}
