import { Navigate, useNavigate } from 'react-router';

import { useAuth } from '../../shared/auth/context.js';
import { LoginLayout } from '../../shared/layout/LoginLayout.jsx';
import { LoginForm } from './components/LoginForm.jsx';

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
