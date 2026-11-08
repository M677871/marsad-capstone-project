import { useCallback, useEffect, useMemo, useState } from 'react';

import { ApiError, apiRequest } from '../api/http.js';
import { AuthContext } from './context.js';
import { clearSession, loadSession, saveSession } from './session.js';

/**
 * Holds the session and, for SIS users, the profile from GET /api/me — role and university
 * always come from the API's verified token, never from anything the browser decides.
 */
export function AuthProvider({ children }) {
  const [session, setSession] = useState(loadSession);
  const [profile, setProfile] = useState(null); // { token, me } | { token, error }

  const signOut = useCallback(() => {
    clearSession();
    setSession(null);
    setProfile(null);
  }, []);

  useEffect(() => {
    if (!session || session.kind !== 'sis') return undefined;
    let active = true;
    apiRequest('/api/me', { token: session.token })
      .then((me) => active && setProfile({ token: session.token, me }))
      .catch((error) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 401) {
          clearSession();
          setSession(null);
          setProfile(null);
        } else {
          setProfile({ token: session.token, error });
        }
      });
    return () => {
      active = false;
    };
  }, [session]);

  // The one-page login (2026-11-07): the backend checks a Platform Admin itself and signs anyone
  // else in at the SIS. The session it starts is exactly the one the old SIS redirect and admin
  // form started; the password is passed straight to the request and kept nowhere.
  const signIn = useCallback(async (identifier, password) => {
    const result = await apiRequest('/api/auth/login', {
      method: 'POST',
      body: { identifier, password },
    });
    const next = { kind: result.kind === 'admin' ? 'admin' : 'sis', token: result.access_token };
    saveSession(next);
    setProfile(null);
    setSession(next);
    return next.kind;
  }, []);

  const request = useCallback(
    async (path, options = {}) => {
      try {
        return await apiRequest(path, { ...options, token: session?.token });
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) signOut();
        throw error;
      }
    },
    [session, signOut],
  );

  const value = useMemo(() => {
    const current = profile && session && profile.token === session.token ? profile : null;
    let status = 'anonymous';
    if (session?.kind === 'admin') status = 'admin';
    else if (session) status = current?.me ? 'ready' : current?.error ? 'error' : 'loading';
    return {
      status,
      kind: session?.kind ?? null,
      // WebSockets cannot set an Authorization header, so the camera and event sockets send
      // this in their first message (never in the URL).
      token: session?.token ?? null,
      me: current?.me ?? null,
      loadError: current?.error ?? null,
      signIn,
      signOut,
      request,
    };
  }, [profile, session, signIn, signOut, request]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
