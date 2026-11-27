import { Navigate } from 'react-router';

import { useAuth } from '../../../shared/auth/context.js';
import { CONTACT } from '../content/contact.jsx';

// Director-only, like its footer link: anyone else is sent back to the dashboard.
export default function Contact() {
  const { me } = useAuth();
  if (me && me.role !== 'director') return <Navigate to="/dashboard" replace />;

  return (
    <>
      <div className="page-intro">
        <h1>Contact us</h1>
      </div>
      {CONTACT.body}
    </>
  );
}
