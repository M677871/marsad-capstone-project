import { useEffect, useId, useRef, useState } from 'react';
import { NavLink } from 'react-router';

function initials(name) {
  const parts = (name ?? '').trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '-';
  return (parts[0][0] + (parts.at(-1)?.[0] ?? '')).toUpperCase();
}

/**
 * Who is signed in and, for roles that have any, the pages that live outside the five-item nav
 * (face enrollment, absence automation, notifications).
 *
 * Spec 7 fixes the nav at five items for every role, and D-UI-7 puts director tools in the user
 * menu rather than the nav. Keeping them here is also what keeps the header calm: three
 * always-visible links per role crowded out the things everybody uses.
 *
 * A student has nothing to put in a menu, so they get a plain identity rather than a button
 * that opens an empty box.
 */
export function UserMenu({ name, links }) {
  const [open, setOpen] = useState(false);
  const wrapper = useRef(null);
  const trigger = useRef(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event) => {
      if (!wrapper.current?.contains(event.target)) setOpen(false);
    };
    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setOpen(false);
        trigger.current?.focus();
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  const identity = (
    <>
      <span className="avatar" aria-hidden="true">
        {initials(name)}
      </span>
      <span className="user-name">{name}</span>
    </>
  );

  if (links.length === 0) return <div className="user-identity">{identity}</div>;

  return (
    <div
      className="user-menu"
      ref={wrapper}
      onBlur={(event) => {
        // Tabbing out of the menu closes it, so it never lingers over the page.
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <button
        type="button"
        className="user-trigger"
        ref={trigger}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        {identity}
        <svg className="chevron" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
      {open && (
        <ul className="user-dropdown" id={panelId}>
          {links.map(([to, label]) => (
            <li key={to}>
              <NavLink to={to} onClick={() => setOpen(false)}>
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
