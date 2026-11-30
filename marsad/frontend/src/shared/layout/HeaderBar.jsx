import { useEffect, useId, useRef, useState } from 'react';
import { NavLink } from 'react-router';

import { initials } from '../utils/initials.js';
import { ThemeToggle } from './ThemeToggle.jsx';
import { UserMenu } from './UserMenu.jsx';

// The one header bar every signed-in surface uses: the university pages (Header) and the
// Platform Admin console (AdminShell). A brand on the left, the navigation centred, the theme
// switch, the person and Sign out on the right. Below 768px the bar keeps only the brand, the
// theme switch and a menu button (three lines); the navigation, the person, their own tools and
// Sign out open together in one panel over the page.
//   nav:   [{ to, label, end?, badge?: { count, label } }]
//   menu:  [[to, label]] for the person's own menu (empty: their name without a menu)
export function HeaderBar({ brand, nav, name, menu = [], onSignOut }) {
  const [expanded, setExpanded] = useState(false);
  const toggle = useRef(null);
  const inner = useRef(null);
  const panel = useRef(null);
  const panelId = useId();

  // On a phone the menu opens over the page; a tap anywhere outside the header closes it.
  useEffect(() => {
    if (!expanded) return undefined;
    const onPointerDown = (event) => {
      if (!inner.current?.contains(event.target)) setExpanded(false);
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [expanded]);

  // The menu button comes after the panel (it sits at the bar's right edge), so opening the
  // panel takes focus to its first item; Escape brings it back to the button.
  useEffect(() => {
    if (expanded && toggle.current?.offsetWidth) panel.current?.querySelector('a, button')?.focus();
  }, [expanded]);

  const leave = () => {
    if (expanded) document.getElementById('main-content')?.focus({ preventScroll: true });
    setExpanded(false);
  };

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
        <div className="header-panel" id={panelId} ref={panel} data-expanded={expanded}>
          <nav aria-label="Main">
            {nav.map(({ to, label, end, badge }) => (
              <NavLink key={to} to={to} end={end} onClick={leave}>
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
          {/* The person's part of the phone menu; on a wider screen it is the user menu and Sign
              out on the right of the bar, so it exists only while the menu is open. */}
          {expanded && (
            <div className="header-account">
              {name && (
                <p className="account-identity">
                  <span className="avatar" aria-hidden="true">{initials(name)}</span>
                  <span className="account-name">{name}</span>
                </p>
              )}
              {menu.length > 0 && (
                <ul className="account-links" aria-label="Your tools">
                  {menu.map(([to, label]) => (
                    <li key={to}>
                      <NavLink to={to} onClick={leave}>{label}</NavLink>
                    </li>
                  ))}
                </ul>
              )}
              <button type="button" className="text-button account-signout" onClick={onSignOut}>
                Sign out
              </button>
            </div>
          )}
        </div>
        <div className="header-actions">
          <ThemeToggle />
          {/* Until the name is known (or if it cannot be loaded), no empty avatar. */}
          {name && <UserMenu name={name} links={menu} />}
          <button type="button" className="text-button header-signout" onClick={onSignOut}>
            Sign out
          </button>
          <button
            ref={toggle}
            type="button"
            className="nav-toggle"
            aria-expanded={expanded}
            aria-controls={panelId}
            onClick={() => setExpanded((open) => !open)}
          >
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
            <span className="visually-hidden">Menu</span>
          </button>
        </div>
      </div>
    </header>
  );
}
