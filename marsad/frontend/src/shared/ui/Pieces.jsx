export function SectionLabel({ children }) {
  return <p className="section-label">{children}</p>;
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

export function Loading({ children = 'Loading…' }) {
  return <p className="loading" role="status">{children}</p>;
}

export function StatusPill({ tone = 'neutral', children }) {
  return <span className={`pill ${tone === 'neutral' ? '' : tone}`.trim()}>{children}</span>;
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
