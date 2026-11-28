import { Link, Navigate, Outlet, useLocation } from 'react-router';

import { MARSAD_LOGO_URL } from '../../../config/env.js';
import { useAuth } from '../../../shared/auth/context.js';
import { Footer } from '../../../shared/layout/Footer.jsx';
import { HeaderBar } from '../../../shared/layout/HeaderBar.jsx';
import { Note } from '../../../shared/ui/Pieces.jsx';
import { useMyAccount } from '../services/admin.service.js';

const NAV = [
  { to: '/admin', label: 'Universities', end: true },
  { to: '/admin/settings', label: 'Settings' },
];

// The Platform Admin console: the same header, colours and container as the university pages,
// with Marsad's own logo (the console belongs to no university) and its two pages.
export function AdminShell() {
  const { status, signOut } = useAuth();
  const account = useMyAccount(status === 'admin');
  const location = useLocation();

  if (status !== 'admin') return <Navigate to="/" replace />;

  const name = account.data?.display_name || account.data?.email || '';
  // A partner still signing in with the password the person who added them chose.
  const temporaryPassword = account.data?.kind === 'partner' && !account.data?.password_changed_at;
  return (
    <div className="shell admin-console">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <HeaderBar
        brand={
          <span className="brand-marsad">
            <img src={MARSAD_LOGO_URL} alt="Marsad" width="84" height="40" />
            <span className="brand-tag">Platform</span>
          </span>
        }
        nav={NAV}
        name={name}
        onSignOut={signOut}
      />
      <main id="main-content" className="content" tabIndex={-1}>
        {temporaryPassword && (
          <Note severity="warning" className="admin-password-note">
            <strong>Your password was chosen by {account.data.added_by ?? 'the person who added you'}.</strong>{' '}
            {location.pathname === '/admin/settings' ? (
              'Change it below, under Password, so only you know it.'
            ) : (
              <>
                <Link to="/admin/settings">Change it in Settings</Link> so only you know it.
              </>
            )}
          </Note>
        )}
        <Outlet />
      </main>
      <Footer plain />
    </div>
  );
}
