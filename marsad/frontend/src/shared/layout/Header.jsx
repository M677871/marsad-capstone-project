import { useBranding } from '../api/branding.js';
import { useUnreviewedFlagCount } from '../api/flags.js';
import { useAuth } from '../auth/context.js';
import { NAV } from '../data/navigation.js';
import { BrandLogo } from '../ui/BrandLogo.jsx';
import { HeaderBar } from './HeaderBar.jsx';
import { useFavicon } from './useFavicon.js';

// The header of the university pages: the university's own logo (fetched live), the five spec
// items, and the person's tools in their menu.
export function Header() {
  const { me, signOut } = useAuth();
  const flagsToReview = useUnreviewedFlagCount().total;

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

  const nav = NAV.map(([to, label]) => ({
    to,
    label,
    badge:
      to === '/proctoring'
        ? { count: flagsToReview, label: `${flagsToReview} ${flagsToReview === 1 ? 'flag' : 'flags'} to review` }
        : undefined,
  }));

  return (
    <HeaderBar
      brand={
        branding.data?.logo_url ? (
          <BrandLogo key={branding.data.logo_url} src={branding.data.logo_url} alt={`${universityName} logo`} />
        ) : (
          <span>{universityName}</span>
        )
      }
      nav={nav}
      name={name}
      menu={menuLinks}
      onSignOut={signOut}
    />
  );
}
