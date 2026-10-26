import { useEffect, useMemo } from 'react';
import { Link, useNavigate } from 'react-router';

import { useAuth } from '../../shared/auth/context.js';
import { completeSisLogin, stripFragment } from '../../shared/auth/sisLogin.js';
import { Footer } from '../../shared/components/Footer.jsx';
import { Card } from '../../shared/components/Pieces.jsx';

/**
 * Where the SIS sends the browser back: redirect_uri#token=…&state=…
 * Checks the state nonce, removes the fragment, then lets /api/me verify the token for real.
 */
export default function AuthCallback() {
  const { signInWithSisToken } = useAuth();
  const navigate = useNavigate();
  const result = useMemo(() => completeSisLogin(window.location.hash), []);

  useEffect(() => {
    // Take the token out of the address bar and history as soon as it has been read.
    stripFragment();
    if (!result.ok) return;
    signInWithSisToken(result.token);
    navigate('/dashboard', { replace: true });
  }, [result, signInWithSisToken, navigate]);

  return (
    <div className="shell">
      <div className="centered">
        <Card>
          {result.ok ? (
            <p>Signing you in…</p>
          ) : (
            <>
              <h1>Sign-in failed</h1>
              <p role="alert" className="error">
                {result.reason}
              </p>
              <p>
                <Link to="/">Back to sign in</Link>
              </p>
            </>
          )}
        </Card>
      </div>
      <Footer plain />
    </div>
  );
}
