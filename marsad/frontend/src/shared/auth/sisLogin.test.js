import { beforeEach, describe, expect, it, vi } from 'vitest';

import { beginSisLogin, callbackUrl, completeSisLogin } from './sisLogin.js';

const STATE_KEY = 'mrsad.login-state';

beforeEach(() => {
  sessionStorage.clear();
  vi.unstubAllEnvs();
});

describe('beginSisLogin', () => {
  it('sends the browser to the SIS with an exact redirect_uri and a fresh state nonce', () => {
    const url = new URL(beginSisLogin());
    expect(`${url.origin}${url.pathname}`).toBe('http://localhost:5173/login');
    expect(url.searchParams.get('redirect_uri')).toBe(callbackUrl());
    const state = url.searchParams.get('state');
    expect(state).toBeTruthy();
    expect(sessionStorage.getItem(STATE_KEY)).toBe(state);
  });

  it('uses a different nonce every time', () => {
    const first = new URL(beginSisLogin()).searchParams.get('state');
    const second = new URL(beginSisLogin()).searchParams.get('state');
    expect(first).not.toBe(second);
  });
});

describe('completeSisLogin', () => {
  it('accepts a callback whose state matches the nonce this browser stored', () => {
    const state = new URL(beginSisLogin()).searchParams.get('state');
    expect(completeSisLogin(`#token=abc.def.ghi&state=${encodeURIComponent(state)}`)).toEqual({
      ok: true,
      token: 'abc.def.ghi',
    });
  });

  it('rejects a forged or replayed callback', () => {
    beginSisLogin();
    const mismatched = completeSisLogin('#token=abc&state=not-the-nonce');
    expect(mismatched.ok).toBe(false);
    expect(mismatched.reason).toContain('did not match');
  });

  it('rejects a callback when this browser never started a sign-in', () => {
    const result = completeSisLogin('#token=abc&state=whatever');
    expect(result.ok).toBe(false);
    expect(result.reason).toContain('did not start in this tab');
  });

  it('rejects an incomplete callback', () => {
    beginSisLogin();
    expect(completeSisLogin('#state=only').ok).toBe(false);
    expect(completeSisLogin('').ok).toBe(false);
  });

  it('consumes the nonce, so the same callback cannot be replayed later', () => {
    const state = new URL(beginSisLogin()).searchParams.get('state');
    const hash = `#token=abc&state=${encodeURIComponent(state)}`;
    expect(completeSisLogin(hash).ok).toBe(true);
    expect(sessionStorage.getItem(STATE_KEY)).toBeNull();
    // A *different* callback after the nonce is gone must fail.
    expect(completeSisLogin('#token=abc&state=other').ok).toBe(false);
  });
});
