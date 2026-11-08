import { useEffect, useRef, useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage } from '../../../shared/ui/Pieces.jsx';

/**
 * The one sign-in form (2026-11-07): a username or email, a password, one button.
 *
 * The password lives only in this component's state while it is typed. It is cleared the moment
 * the form is sent, never stored, never put in a URL and never logged. Which account it belongs
 * to (a Platform Admin, or a university user signed in at the SIS by the backend) is the
 * server's business: every refusal comes back as the same message.
 */
export function LoginForm({ onSignedIn }) {
  const { signIn } = useAuth();
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const first = useRef(null);

  useEffect(() => {
    first.current?.focus();
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (submitting) return;
    const typed = password;
    setPassword('');
    setError(null);
    setSubmitting(true);
    try {
      onSignedIn(await signIn(identifier, typed));
    } catch (caught) {
      setError(caught);
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label="Sign in" className="login-form">
      <label>
        Username or email
        <input
          ref={first}
          type="text"
          name="username"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          required
          value={identifier}
          onChange={(e) => setIdentifier(e.target.value)}
        />
      </label>
      <label>
        Password
        <input
          type="password"
          name="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      <ErrorMessage error={error} />
      <button type="submit" className="primary" disabled={submitting}>
        {submitting ? 'Signing in…' : 'Login'}
      </button>
    </form>
  );
}
