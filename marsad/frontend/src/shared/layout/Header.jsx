import { NavLink } from 'react-router';

import { useBranding } from '../api/branding.js';
import { useAuth } from '../auth/context.js';
import { NAV } from '../data/navigation.js';
import { BrandLogo } from '../ui/BrandLogo.jsx';
import { ThemeToggle } from './ThemeToggle.jsx';
import { useFavicon } from './useFavicon.js';
import { UserMenu } from './UserMenu.jsx';

export function Header() {
  const { me, signOut } = useAuth();

  const branding = useBranding();
  useFavicon(branding.data?.logo_url);

  const name = me?.profile?.name ?? me?.sis_user_id ?? '';
  const universityName = branding.data?.name ?? me?.university?.name ?? '';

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
