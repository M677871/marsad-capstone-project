// Mrsad's side of the "Login with SIS" handshake (IMPLEMENTATION_PLAN.md §6.2).
//
// Mrsad never sees the password. It sends the browser to the SIS's hosted login page with a
// `state` nonce, and the SIS returns to `redirect_uri#token=…&state=…`. The token arrives in the
// URL fragment, which browsers never send to any server.

const STATE_KEY = 'mrsad.login-state';

export const SIS_LOGIN_URL = import.meta.env.VITE_SIS_LOGIN_URL ?? 'http://localhost:5173/login';

/** Must match an entry in the SIS's ALLOWED_REDIRECT_URIS exactly. */
export function callbackUrl() {
  return import.meta.env.VITE_AUTH_CALLBACK_URL ?? `${window.location.origin}/auth/callback`;
}

function newState() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  const bytes = new Uint8Array(16);
  globalThis.crypto.getRandomValues(bytes);
  return [...bytes].map((b) => b.toString(16).padStart(2, '0')).join('');
}

/** Stores a fresh nonce and returns the SIS URL to send the browser to. */
export function beginSisLogin() {
  const state = newState();
  sessionStorage.setItem(STATE_KEY, state);
  const url = new URL(SIS_LOGIN_URL);
  url.searchParams.set('redirect_uri', callbackUrl());
  url.searchParams.set('state', state);
  return url.toString();
}

// The nonce may only be consumed once, but React can evaluate a component body more than once
// (StrictMode, re-renders). Remembering the verdict for a given fragment keeps the check
// idempotent without weakening it: a different fragment still has to match a stored nonce.
let lastVerdict = null;

/**
 * Reads the callback fragment and checks it against the stored nonce. The nonce is consumed
 * either way, so a replayed callback cannot be accepted twice.
 */
export function completeSisLogin(hash) {
  if (lastVerdict && lastVerdict.hash === hash) return lastVerdict.result;
  const result = evaluateCallback(hash);
  lastVerdict = { hash, result };
  return result;
}

function evaluateCallback(hash) {
  const expected = sessionStorage.getItem(STATE_KEY);
  sessionStorage.removeItem(STATE_KEY);

  const fragment = new URLSearchParams((hash ?? '').replace(/^#/, ''));
  const token = fragment.get('token');
  const state = fragment.get('state');

  if (!token || !state) return { ok: false, reason: 'The sign-in response was incomplete.' };
  if (!expected) {
    return { ok: false, reason: 'This sign-in did not start in this tab. Please sign in again.' };
  }
  if (state !== expected) {
    return { ok: false, reason: 'The sign-in response did not match this browser’s request.' };
  }
  return { ok: true, token };
}

/** Removes the fragment so the token does not linger in the address bar or history. */
export function stripFragment() {
  window.history.replaceState(null, '', window.location.pathname + window.location.search);
}
