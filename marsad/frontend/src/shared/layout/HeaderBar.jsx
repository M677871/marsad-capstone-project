import { useEffect, useId, useRef, useState } from 'react';
import { NavLink } from 'react-router';

import { ThemeToggle } from './ThemeToggle.jsx';
import { UserMenu } from './UserMenu.jsx';

// The one header bar every signed-in surface uses: the university pages (Header) and the
// Platform Admin console (AdminShell). A brand on the left, the navigation centred, the theme
// switch, the person and Sign out on the right; below 768px the navigation moves behind a Menu
// button and opens over the page.
//   nav:   [{ to, label, end?, badge?: { count, label } }]
//   menu:  [[to, label]] for the person's own menu (empty: their name without a menu)
export function HeaderBar({ brand, nav, name, menu = [], onSignOut }) {
  const [expanded, setExpanded] = useState(false);
  const toggle = useRef(null);
  const inner = useRef(null);
  const navId = useId();

  // On a phone the menu opens over the page; a tap anywhere outside the header closes it.
  useEffect(() => {
    if (!expanded) return undefined;
    const onPointerDown = (event) => {
      if (!inner.current?.contains(event.target)) setExpanded(false);
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [expanded]);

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
        <div className="brand">{brand}</div>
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
          {nav.map(({ to, label, end, badge }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => {
                if (expanded) document.getElementById('main-content')?.focus({ preventScroll: true });
                setExpanded(false);
              }}
            >
              {label}
              {badge?.count > 0 && (
                <>
                  <span className="nav-badge" aria-hidden="true">
                    {badge.count > 99 ? '99+' : badge.count}
                  </span>
                  <span className="visually-hidden">, {badge.label}</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="header-actions">
          <ThemeToggle />
          {/* Until the name is known (or if it cannot be loaded), no empty avatar. */}
          {name && <UserMenu name={name} links={menu} />}
          <button type="button" className="text-button" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}
