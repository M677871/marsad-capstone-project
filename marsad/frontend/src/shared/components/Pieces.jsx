export function SectionLabel({ children }) {
  return <p className="section-label">{children}</p>;
}

export function Card({ children, ...rest }) {
  return (
    <div className="card" {...rest}>
      {children}
    </div>
  );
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

