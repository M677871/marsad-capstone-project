import { useEffect, useId, useRef, useState } from 'react';
import { NavLink } from 'react-router';

function initials(name) {
  const parts = (name ?? '').trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '-';
  return (parts[0][0] + (parts.at(-1)?.[0] ?? '')).toUpperCase();
}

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
    document.addEventListener('pointerdown', onPointerDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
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
      onKeyDown={(event) => {
        if (open && event.key === 'Escape') {
          event.stopPropagation();
          setOpen(false);
          trigger.current?.focus();
        }
      }}
      onBlur={(event) => {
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
      <ul className="user-dropdown" id={panelId} hidden={!open}>
        {links.map(([to, label]) => (
          <li key={to}>
            <NavLink
              to={to}
              onClick={() => {
                setOpen(false);
                trigger.current?.focus();
              }}
            >
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </div>
  );
}
