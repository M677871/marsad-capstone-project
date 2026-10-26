import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';

import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage } from '../../../shared/components/Pieces.jsx';
import { LoginLayout } from '../../../shared/components/LoginLayout.jsx';

/**
 * Mrsad's own local account — the single exception to "no local accounts" (spec §4.2). It is
 * scoped to platform administration and never grants access to university data.
 */
export default function AdminLogin() {
  const { status, signInAsAdmin } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  if (status === 'admin') return <Navigate to="/admin" replace />;

  async function submit(event) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await signInAsAdmin(email, password);
      navigate('/admin', { replace: true });
    } catch (caught) {
      setPassword('');
      setError(caught);
      setSubmitting(false);
    }
  }

  return (
    <LoginLayout admin>
      <h1>Platform administration</h1>
      <p className="login-lede">
        For Mrsad&apos;s own administrators. University staff and students sign in through their
        SIS.
      </p>
      <form onSubmit={submit} aria-label="Admin sign in" className="login-form">
        <label>
          Email
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <ErrorMessage error={error} />
        <button type="submit" className="primary" disabled={submitting}>
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
      <p className="meta">
        <Link to="/">Back</Link>
      </p>
    </LoginLayout>
  );
}
