import { useEffect, useRef, useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { PasswordField } from '../../../shared/ui/PasswordField.jsx';
import { ErrorMessage } from '../../../shared/ui/Pieces.jsx';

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
      <PasswordField
        label="Password"
        name="password"
        autoComplete="current-password"
        required
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <ErrorMessage error={error} />
      <button type="submit" className="primary" disabled={submitting} aria-busy={submitting}>
        {submitting ? 'Signing in…' : 'Login'}
      </button>
    </form>
  );
}
