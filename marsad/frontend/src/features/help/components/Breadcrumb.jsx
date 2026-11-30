import { Link } from 'react-router';

import { helpLink } from '../utils/content.js';

// Help › Category › This page. trail: plain text, or { label, to } for a link (a Help hash id).
// The last part is the page itself, not a link.
export function Breadcrumb({ trail = [], current }) {
  return (
    <nav aria-label="Breadcrumb" className="hc-crumbs">
      <ol>
        <li>
          <Link to={helpLink()}>Help</Link>
        </li>
        {trail.filter(Boolean).map((part) => {
          const { label, to } = typeof part === 'string' ? { label: part } : part;
          return <li key={label}>{to ? <Link to={helpLink(to)}>{label}</Link> : label}</li>;
        })}
        <li aria-current="page">{current}</li>
      </ol>
    </nav>
  );
}
