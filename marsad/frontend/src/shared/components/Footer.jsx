import { Link } from 'react-router';

// Spec 7: a footer on every page, low-emphasis (version plus a link to Help), centred.
export function Footer({ plain = false }) {
  return (
    <footer className="site-footer">
      <span>Mrsad v0.1.0</span>
      {!plain && (
        <>
          <span aria-hidden="true">·</span>
          <Link to="/help">Help</Link>
        </>
      )}
    </footer>
  );
}
