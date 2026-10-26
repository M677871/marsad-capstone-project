import { Navigate, useNavigate } from 'react-router';

import { useAuth } from '../../shared/auth/context.js';
import { beginSisLogin } from '../../shared/auth/sisLogin.js';
import { LoginLayout } from '../../shared/components/LoginLayout.jsx';

/**
 * Spec §4.1.2: exactly two entry points.
 *  - "Login with SIS" hands the browser to the SIS's own login page — Mrsad never sees a
 *    university password.
 *  - "Login as Admin" is Mrsad's own local account, used to onboard universities.
 *
 * The first is the page's one call to action; the second is deliberately quieter, because it
 * serves a handful of platform administrators rather than everybody who opens this page.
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
      <div className="login-actions">
        <button
          type="button"
          className="primary"
          onClick={() => {
            window.location.assign(beginSisLogin());
          }}
        >
          Login with SIS
        </button>
        <button type="button" className="link" onClick={() => navigate('/admin/login')}>
          Login as Admin
        </button>
      </div>
    </LoginLayout>
  );
}
