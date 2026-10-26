import { Navigate, useLocation } from 'react-router';

import { useAuth } from '../auth/context.js';
import { ErrorMessage } from './ErrorMessage.jsx';

export function RequireDirector({ children }) {
  const { status, loadError, signOut } = useAuth();
  const location = useLocation();

  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (status === 'loading') return <p>Loading…</p>;
  if (status === 'error') {
    return (
      <main>
        <ErrorMessage error={loadError} />
        <button type="button" onClick={signOut}>
          Sign out
        </button>
      </main>
    );
  }
  return children;
}
