import { useEffect, useId, useRef, useState } from 'react';
import { NavLink } from 'react-router';

import { useBranding } from '../api/branding.js';
import { useUnreviewedFlagCount } from '../api/flags.js';
import { useAuth } from '../auth/context.js';
import { NAV } from '../data/navigation.js';
import { BrandLogo } from '../ui/BrandLogo.jsx';
import { ThemeToggle } from './ThemeToggle.jsx';
import { useFavicon } from './useFavicon.js';
import { UserMenu } from './UserMenu.jsx';

export function Header() {
  const { me, signOut } = useAuth();
  const [expanded, setExpanded] = useState(false);
  const toggle = useRef(null);
  const navId = useId();
  const inner = useRef(null);
  const flagsToReview = useUnreviewedFlagCount().total;

  // On a phone the menu opens over the page; a tap anywhere outside the header closes it.
  useEffect(() => {
    if (!expanded) return undefined;
    const onPointerDown = (event) => {
      if (!inner.current?.contains(event.target)) setExpanded(false);
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [expanded]);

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
      <div
        className="site-header-inner"
        ref={inner}
        onKeyDown={(event) => {
          if (event.key === 'Escape' && expanded && toggle.current?.offsetWidth) {
            setExpanded(false);
            toggle.current.focus();
          }
        }}
      >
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
        <button
          ref={toggle}
          type="button"
          className="nav-toggle"
          aria-expanded={expanded}
          aria-controls={navId}
          onClick={() => setExpanded((open) => !open)}
        >
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M4 6h16M4 12h16M4 18h16" />
          </svg>
          <span>Menu</span>
        </button>
        <nav id={navId} aria-label="Main" data-expanded={expanded}>
          {NAV.map(([to, label]) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => {
                if (expanded) document.getElementById('main-content')?.focus({ preventScroll: true });
                setExpanded(false);
              }}
            >
              {label}
              {to === '/proctoring' && flagsToReview > 0 && (
                <>
                  <span className="nav-badge" aria-hidden="true">
                    {flagsToReview > 99 ? '99+' : flagsToReview}
                  </span>
                  <span className="visually-hidden">
                    , {flagsToReview} {flagsToReview === 1 ? 'flag' : 'flags'} to review
                  </span>
                </>
              )}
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
