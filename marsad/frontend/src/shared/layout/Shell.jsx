import { Navigate, Outlet, useLocation } from 'react-router';

import { useAuth } from '../auth/context.js';
import { Footer } from './Footer.jsx';
import { Header } from './Header.jsx';
import { ErrorMessage, Loading } from '../ui/Pieces.jsx';

export function Shell() {
  const { status, loadError, signOut } = useAuth();
  const location = useLocation();

  if (status === 'anonymous') return <Navigate to="/" replace state={{ from: location.pathname }} />;
  if (status === 'admin') return <Navigate to="/admin" replace />;
  if (status === 'loading') {
    return (
      <div className="shell">
        <main className="content">
          <Loading>Loading your account…</Loading>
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
      <a className="skip-link" href="#main-content">Skip to content</a>
      <Header />
      <main id="main-content" className="content" tabIndex={-1}>
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
