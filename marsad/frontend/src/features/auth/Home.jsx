import { Navigate, useNavigate } from 'react-router';

import { useAuth } from '../../shared/auth/context.js';
import { LoginLayout } from '../../shared/layout/LoginLayout.jsx';
import { LoginForm } from './components/LoginForm.jsx';

/**
 * The one sign-in page (2026-11-07, the team's decision; it replaces spec §4.1.2's two buttons).
 *
 * Everybody signs in here with a username or email and a password. A Platform Admin is checked
 * by Mrsad itself; anyone else is signed in at the SIS by Mrsad's backend, in the background, so
 * the SIS is never shown. The token that comes back is kept exactly as the old redirect kept it,
 * and each role lands where it always did.
 */
export default function Home() {
  const { status } = useAuth();
  const navigate = useNavigate();

  if (status === 'ready') return <Navigate to="/dashboard" replace />;
  if (status === 'admin') return <Navigate to="/admin" replace />;

  return (
    <LoginLayout>
      <h1>Attendance &amp; exam proctoring</h1>
      <p className="login-lede">Sign in with your university account to continue.</p>
      <LoginForm
        onSignedIn={(kind) => navigate(kind === 'admin' ? '/admin' : '/dashboard', { replace: true })}
      />
    </LoginLayout>
  );
}
