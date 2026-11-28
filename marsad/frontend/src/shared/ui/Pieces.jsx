import { Icon } from './Icon.jsx';

export function SectionLabel({ children, className = '' }) {
  return <p className={`section-label ${className}`.trim()}>{children}</p>;
}

export function Card({ children, className = '', ...rest }) {
  return (
    <div className={`card ${className}`.trim()} {...rest}>
      {children}
    </div>
  );
}

export function ScrollRegion({ label, className = 'table-wrap', children, ...rest }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className={className} {...rest}>
      {children}
    </div>
  );
}

// The top of a page: its title, an optional line under it, and an optional aside on the right
// (a counter, a button). Every page uses it, so titles share one size and one rhythm.
export function PageHeader({ title, subtitle, aside, className = '', titleProps }) {
  return (
    <div className={`page-intro ${className}`.trim()}>
      <div className="page-intro-text">
        <h1 {...titleProps}>{title}</h1>
        {subtitle && <p className="meta page-subtitle">{subtitle}</p>}
      </div>
      {aside && <div className="page-intro-aside">{aside}</div>}
    </div>
  );
}

const SKELETON_ROWS = { lines: 3, table: 4, cards: 2, tiles: 4, chart: 1 };

// A spinner and a line of text, or, given a shape, a skeleton of what is about to appear. The
// text stays in the page either way (visually hidden under a skeleton) for screen readers.
export function Loading({ children = 'Loading…', shape, rows }) {
  if (!shape) return <p className="loading" role="status">{children}</p>;
  const count = rows ?? SKELETON_ROWS[shape] ?? 3;
  return (
    <div className={`skeleton-group skeleton-${shape}`} role="status">
      <span className="visually-hidden">{children}</span>
      {Array.from({ length: count }, (_, index) => (
        <span key={index} className="skeleton" aria-hidden="true">
          {shape === 'cards' && (
            <>
              <span className="skeleton-line short" />
              <span className="skeleton-line wide" />
              <span className="skeleton-line" />
            </>
          )}
          {shape === 'tiles' && (
            <>
              <span className="skeleton-line short" />
              <span className="skeleton-line figure" />
            </>
          )}
        </span>
      ))}
    </div>
  );
}

const SEVERITY_OF_TONE = { danger: 'critical' };
const DEFAULT_ICON = { critical: 'critical', warning: 'warning' };

// One status, one look everywhere: colour, plus an icon or a dot, plus the words. Colour is never
// the only signal. severity: critical | warning | info | success | neutral.
export function StatusBadge({ severity = 'neutral', icon, children, className = '' }) {
  const iconName = icon === undefined ? DEFAULT_ICON[severity] : icon;
  return (
    <span
      className={`pill ${severity === 'neutral' ? '' : severity} ${iconName ? 'has-icon' : ''} ${className}`
        .replace(/\s+/g, ' ')
        .trim()}
    >
      {iconName && <Icon name={iconName} size={13} />}
      {children}
    </span>
  );
}

// The older name, with the older tones (neutral | success | warning | danger); always a dot.
export function StatusPill({ tone = 'neutral', children }) {
  return (
    <StatusBadge severity={SEVERITY_OF_TONE[tone] ?? tone} icon={false} className={tone === 'danger' ? 'danger' : ''}>
      {children}
    </StatusBadge>
  );
}

// Something that must not be missed: an icon, a bold title, details and, if it needs one, an
// action. It stays until the person acts on it; nothing here dismisses itself.
export function AlertCard({ severity = 'critical', title, children, actions, pulse = false, className = '', ...rest }) {
  return (
    <div className={`alert-card ${severity} ${className}`.trim()} {...rest}>
      <span className="alert-icon">
        <Icon name={severity === 'neutral' ? 'info' : severity} size={20} />
      </span>
      <div className="alert-body">
        <p className="alert-title">
          {pulse && <span className="pulse-dot" aria-hidden="true" />}
          {title}
        </p>
        {children && <div className="alert-text">{children}</div>}
      </div>
      {actions && <div className="alert-actions">{actions}</div>}
    </div>
  );
}

// An explanatory note: quieter than an alert, but clearly set apart from the content around it.
export function Note({ severity = 'info', children, className = '' }) {
  return (
    <div className={`note ${severity} ${className}`.trim()}>
      <Icon name={severity} size={16} />
      <div>{children}</div>
    </div>
  );
}

// Nothing to show, said on purpose: an icon, a sentence, and somewhere to go next.
export function EmptyState({ icon = 'inbox', title, children, actions, compact = false, className = '', ...rest }) {
  return (
    <div className={`empty-state ${compact ? 'compact' : ''} ${className}`.replace(/\s+/g, ' ').trim()} {...rest}>
      <span className="empty-icon">
        <Icon name={icon} size={compact ? 18 : 28} />
      </span>
      <div className="empty-body">
        {title && <p className="empty-title">{title}</p>}
        {children && <div className="empty-text">{children}</div>}
        {actions && <div className="empty-actions">{actions}</div>}
      </div>
    </div>
  );
}

export function ErrorMessage({ error }) {
  if (!error) return null;
  const details = Array.isArray(error.details) ? error.details : [];
  return (
    <div role="alert" className="error">
      <p>{error.message}</p>
      {details.length > 0 && (
        <ul>
          {details.map((detail) => (
            <li key={`${detail.path}:${detail.message}`}>
              {detail.path ? `${detail.path}: ` : ''}
              {detail.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
