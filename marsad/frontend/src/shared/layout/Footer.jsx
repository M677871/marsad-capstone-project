import { Link } from 'react-router';

import { useAuth } from '../auth/context.js';

export function Footer({ plain = false }) {
  const { me } = useAuth();
  const isDirector = me?.role === 'director';

  return (
    <footer className="site-footer">
      <span>Marsad v0.1.0</span>
      {!plain && (
        <>
          <span aria-hidden="true">·</span>
          <Link to="/help">Help</Link>
          <span aria-hidden="true">·</span>
          <Link to="/privacy">Privacy</Link>
          {isDirector && (
            <>
              <span aria-hidden="true">·</span>
              <Link to="/contact">Contact us</Link>
            </>
          )}
        </>
      )}
    </footer>
  );
}
