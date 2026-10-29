import { Navigate, Outlet, useLocation } from 'react-router';

import { useAuth } from '../auth/context.js';
import { Footer } from './Footer.jsx';
import { Header } from './Header.jsx';
import { ErrorMessage } from '../ui/Pieces.jsx';

/** The university-facing shell: header with the live logo and five nav items, plus the footer. */
export function Shell() {
  const { status, loadError, signOut } = useAuth();
  const location = useLocation();

  if (status === 'anonymous') return <Navigate to="/" replace state={{ from: location.pathname }} />;
  if (status === 'admin') return <Navigate to="/admin" replace />;
  if (status === 'loading') {
    return (
      <div className="shell">
        <main className="content">
          <p>Loading…</p>
        </main>
        <Footer plain />
      </div>
    );
  }
  if (status === 'error') {
    return (
      <div className="shell">
        <main className="content">
          <ErrorMessage error={loadError} />
          <button type="button" onClick={signOut}>
            Sign out
          </button>
        </main>
        <Footer plain />
      </div>
    );
  }

  return (
    <div className="shell">
      <Header />
      <main className="content">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
