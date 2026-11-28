import { useEffect, useRef } from 'react';
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router';

import { useAuth } from '../../../shared/auth/context.js';
import { reportsSearch } from '../utils/filters.js';

/** A page of its own for one exam report or one session register, with a way back. */
export default function ReportDetailFrame({ title, children }) {
  const { me } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [params] = useSearchParams();
  const heading = useRef(null);

  useEffect(() => {
    document.documentElement.scrollTop = 0;
    heading.current?.focus({ preventScroll: true });
  }, [location.pathname]);

  // These reports list other people; a student's Reports page is their own record.
  if (me?.role === 'student') return <Navigate to="/reports" replace />;

  const back = () => {
    // Opened from the Reports page: step back to it, which restores its tables as they were.
    if (location.state?.fromReports) navigate(-1);
    else navigate({ pathname: '/reports', search: reportsSearch(params) });
  };

  return (
    <div className="feature-page reports-workspace report-detail">
      <div className="row">
        <button type="button" className="report-back" onClick={back}>
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <path d="M15 18l-6-6 6-6" />
          </svg>
          Back to Reports
        </button>
      </div>
      <h1 className="visually-hidden" ref={heading} tabIndex={-1}>
        {title}
      </h1>
      {children}
    </div>
  );
}
