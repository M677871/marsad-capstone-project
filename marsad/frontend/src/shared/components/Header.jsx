import { useQuery } from '@tanstack/react-query';
import { NavLink } from 'react-router';

import { useAuth } from '../auth/context.js';
import { NAV } from '../navigation/app-navigation.js';
import { BrandLogo } from './BrandLogo.jsx';
import { ThemeToggle } from './ThemeToggle.jsx';
import { UserMenu } from './UserMenu.jsx';

export function Header() {
  const { me, request, signOut } = useAuth();

  // The university logo is never hardcoded: it is fetched live from the SIS via the Mrsad API.
  const branding = useQuery({
    queryKey: ['branding'],
    queryFn: () => request('/api/branding'),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

  const name = me?.profile?.name ?? me?.sis_user_id ?? '';
  const universityName = branding.data?.name ?? me?.university?.name ?? '';

  // Enrollment is a director-only administrative action (spec 4.3). Like the other tools it
  // lives in the user menu rather than in the nav, which the spec fixes at five items.
  const menuLinks = [];
  if (me?.role === 'director') {
    menuLinks.push(['/enrollment', 'Face enrollment'], ['/course-settings', 'Absence automation']);
  }
  if (me?.role === 'director' || me?.role === 'instructor') {
    menuLinks.push(['/notifications', 'Notifications']);
  }

  return (
    <header className="site-header">
      <div className="site-header-inner">
        <div className="brand">
          {branding.data?.logo_url ? (
            <BrandLogo
              key={branding.data.logo_url}
              src={branding.data.logo_url}
              alt={`${universityName} logo`}
            />
          ) : (
            <span>{universityName}</span>
          )}
        </div>
        <nav aria-label="Main">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to}>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="header-actions">
          <ThemeToggle />
          <UserMenu name={name} links={menuLinks} />
          <button type="button" className="text-button" onClick={signOut}>
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}
