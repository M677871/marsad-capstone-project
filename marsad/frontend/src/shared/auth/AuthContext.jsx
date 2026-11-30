import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { ApiError, apiRequest } from '../api/http.js';
import { AuthContext } from './context.js';
import { clearSession, loadSession, saveSession } from './session.js';

export function AuthProvider({ children }) {
  const [session, setSession] = useState(loadSession);
  const [profile, setProfile] = useState(null);
  // The session every request uses. It changes in the same moment as the state, so a request
  // started right after sign-in, sign-out or a token renewal (an admin's password change, after
  // which the old token is refused) already carries the right token.
  const latest = useRef(session);
  const applySession = useCallback((next) => {
    latest.current = next;
    setSession(next);
  }, []);

  // Answers are cached by what was asked, not by who asked. One browser tab can serve two people
  // one after the other, so a change of user forgets every cached answer: the next user must
  // never see, or act on, the previous user's courses, classes or reports.
  const queryClient = useQueryClient();
  const forgetCachedAnswers = useCallback(() => queryClient.clear(), [queryClient]);

  const signOut = useCallback(() => {
    clearSession();
    applySession(null);
    setProfile(null);
    forgetCachedAnswers();
  }, [applySession, forgetCachedAnswers]);

  useEffect(() => {
    if (!session || session.kind !== 'sis') return undefined;
    let active = true;
    apiRequest('/api/me', { token: session.token })
      .then((me) => active && setProfile({ token: session.token, me }))
      .catch((error) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 401) {
          clearSession();
          applySession(null);
          setProfile(null);
          forgetCachedAnswers();
        } else {
          setProfile({ token: session.token, error });
        }
      });
    return () => {
      active = false;
    };
  }, [session, applySession, forgetCachedAnswers]);

  const signIn = useCallback(async (identifier, password) => {
    const result = await apiRequest('/api/auth/login', {
      method: 'POST',
      body: { identifier, password },
    });
    const next = { kind: result.kind === 'admin' ? 'admin' : 'sis', token: result.access_token };
    forgetCachedAnswers();
    saveSession(next);
    setProfile(null);
    applySession(next);
    return next.kind;
  }, [applySession, forgetCachedAnswers]);

  // A Platform Admin who changes their password gets a fresh token for this session; every
  // token issued before the change stops working on the server.
  const renewToken = useCallback(
    (token) => {
      if (!latest.current) return;
      const next = { ...latest.current, token };
      saveSession(next);
      applySession(next);
    },
    [applySession],
  );

  const request = useCallback(
    async (path, options = {}) => {
      const token = latest.current?.token;
      try {
        return await apiRequest(path, { ...options, token });
      } catch (error) {
        // A 401 for a token that has since been replaced is not a reason to sign out.
        if (error instanceof ApiError && error.status === 401 && latest.current?.token === token) {
          signOut();
        }
        throw error;
      }
    },
    [signOut],
  );

  const value = useMemo(() => {
    const current = profile && session && profile.token === session.token ? profile : null;
    let status = 'anonymous';
    if (session?.kind === 'admin') status = 'admin';
    else if (session) status = current?.me ? 'ready' : current?.error ? 'error' : 'loading';
    return {
      status,
      kind: session?.kind ?? null,
      token: session?.token ?? null,
      me: current?.me ?? null,
      loadError: current?.error ?? null,
      signIn,
      signOut,
      renewToken,
      request,
    };
  }, [profile, session, signIn, signOut, renewToken, request]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
