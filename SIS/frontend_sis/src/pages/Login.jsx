import { useMemo, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router';

import { apiRequest } from '../api/client.js';
import { useAuth } from '../auth/context.js';
import { buildCallbackUrl, parseLoginParams } from '../auth/hostedLogin.js';
import { navigateAway } from '../auth/navigation.js';
import { ErrorMessage } from '../components/ErrorMessage.jsx';
import { PasswordField } from '../components/PasswordField.jsx';

const FRIENDLY_ERRORS = {
  invalid_redirect_uri:
    'This application is not allowed to use SIS sign-in: its return address is not on the ' +
    'allowlist. You have not been signed in.',
  invalid_credentials: 'Invalid email or password.',
};

function friendly(error) {
  const message = FRIENDLY_ERRORS[error.code];
  return message ? { ...error, message, details: undefined } : error;
}

/**
 * Two modes, chosen by the URL:
 *  - /login                                   → director sign-in to this admin console
 *  - /login?redirect_uri=…&state=…            → hosted sign-in for a relying party (Marsad),
 *                                               IMPLEMENTATION_PLAN.md §6.2
 */
export default function Login() {
  const location = useLocation();
  const navigate = useNavigate();
  const { status, signIn } = useAuth();
  const params = useMemo(() => parseLoginParams(location.search), [location.search]);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  if (params.mode === 'invalid') {
    return (
      <main className="login">
        <h1>Sign in</h1>
        <p role="alert" className="error">
          This sign-in link is invalid: {params.reason}. Return to the application you came from
          and try again.
        </p>
      </main>
    );
  }

  if (params.mode === 'console' && status === 'ready') {
    return <Navigate to="/universities" replace />;
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (params.mode === 'hosted') {
        // The SIS API validates redirect_uri against its allowlist before the credentials.
        const result = await apiRequest('/auth/login', {
          method: 'POST',
          body: { email, password, redirect_uri: params.redirectUri },
        });
        setPassword('');
        navigateAway(buildCallbackUrl(params.redirectUri, result.token, params.state));
        return; // the browser is leaving this page
      }
      await signIn(email, password);
      navigate(location.state?.from ?? '/universities', { replace: true });
    } catch (caught) {
      setPassword('');
      setError(friendly(caught));
      setSubmitting(false);
    }
  }

  return (
    <main className="login">
      <h1>Mock SIS — Sign in</h1>
      {params.mode === 'hosted' ? (
        <p className="notice">
          Sign in to continue to <strong>{params.target}</strong>. Your password is sent only to
          the SIS; that application receives a signed sign-in token, never your password.
        </p>
      ) : (
        <p className="notice">Administration console for university directors.</p>
      )}
      <form onSubmit={handleSubmit} aria-label="Sign in">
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
        <PasswordField
          label="Password"
          name="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <ErrorMessage error={error} />
        <button type="submit" disabled={submitting}>
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </main>
  );
}
