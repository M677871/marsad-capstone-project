import { NavLink, Outlet } from 'react-router';

import { useAuth } from '../auth/context.js';

const LINKS = [
  ['/universities', 'University'],
  ['/students', 'Students'],
  ['/instructors', 'Instructors'],
  ['/courses', 'Courses'],
  ['/sections', 'Sections'],
];

export function Layout() {
  const { me, signOut } = useAuth();
  return (
    <div className="layout">
      <header>
        <strong>Mock SIS</strong> — {me.university.name}
        <nav aria-label="Main">
          {LINKS.map(([to, label]) => (
            <NavLink key={to} to={to}>
              {label}
            </NavLink>
          ))}
        </nav>
        <span className="account">
          {me.profile?.name ?? me.user.email} (director){' '}
          <button type="button" onClick={signOut}>
            Sign out
          </button>
        </span>
      </header>
      <main>
        <Outlet />
      </main>
    </div>
  );
}
