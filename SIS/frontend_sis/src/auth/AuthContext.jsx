import { useCallback, useEffect, useMemo, useState } from 'react';

import { ApiError, apiRequest } from '../api/client.js';
import { AuthContext } from './context.js';
import { clearSession, loadSession, saveSession } from './session.js';

const NOT_DIRECTOR_MESSAGE =
  'The SIS admin console is for directors. Instructors and students sign in through Marsad.';

export function AuthProvider({ children }) {
  const [session, setSession] = useState(loadSession);
  // Profile loaded from GET /auth/me for the current token: { token, me } or { token, error }.
  const [profile, setProfile] = useState(null);

  const signOut = useCallback(() => {
    clearSession();
    setSession(null);
    setProfile(null);
  }, []);

  useEffect(() => {
    if (!session) return undefined;
    let active = true;
    apiRequest('/auth/me', { token: session.token })
      .then((me) => {
        if (!active) return;
        if (me.user.role !== 'director') {
          clearSession();
          setSession(null);
          setProfile(null);
          return;
        }
        setProfile({ token: session.token, me });
      })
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

  const signIn = useCallback(async (email, password) => {
    const result = await apiRequest('/auth/login', { method: 'POST', body: { email, password } });
    if (result.user.role !== 'director') {
      throw new ApiError(403, 'not_director', NOT_DIRECTOR_MESSAGE);
    }
    const next = { token: result.token };
    saveSession(next);
    setProfile(null);
    setSession(next);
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
    if (session) status = current?.me ? 'ready' : current?.error ? 'error' : 'loading';
    return {
      status,
      me: current?.me ?? null,
      loadError: current?.error ?? null,
      universityId: current?.me?.user.university_id ?? null,
      signIn,
      signOut,
      request,
    };
  }, [profile, session, signIn, signOut, request]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
