import { describe, expect, it } from 'vitest';

import { MAX_STATE_LENGTH, buildCallbackUrl, parseLoginParams } from './hostedLogin.js';

const CALLBACK = 'http://localhost:5174/auth/callback';
const query = (params) => `?${new URLSearchParams(params).toString()}`;

describe('parseLoginParams', () => {
  it('is the director console when no hosted-login parameters are present', () => {
    expect(parseLoginParams('')).toEqual({ mode: 'console' });
    expect(parseLoginParams('?foo=bar')).toEqual({ mode: 'console' });
  });

  it('accepts a well-formed hosted login request', () => {
    expect(parseLoginParams(query({ redirect_uri: CALLBACK, state: 'n0nce' }))).toEqual({
      mode: 'hosted',
      redirectUri: CALLBACK,
      state: 'n0nce',
      target: 'http://localhost:5174',
    });
  });

  it.each([
    [{ state: 'n0nce' }, 'does not say where to return'],
    [{ redirect_uri: CALLBACK }, 'missing its state'],
    [{ redirect_uri: CALLBACK, state: '' }, 'missing its state'],
    [{ redirect_uri: 'not a url', state: 's' }, 'not a valid URL'],
    [{ redirect_uri: 'javascript:alert(1)', state: 's' }, 'http or https'],
    [{ redirect_uri: 'data:text/html,hi', state: 's' }, 'http or https'],
    [{ redirect_uri: `${CALLBACK}#existing`, state: 's' }, 'fragment or credentials'],
    [{ redirect_uri: 'http://user:pw@localhost:5174/cb', state: 's' }, 'fragment or credentials'],
    [{ redirect_uri: CALLBACK, state: 'x'.repeat(MAX_STATE_LENGTH + 1) }, 'too long'],
  ])('rejects %o', (params, reason) => {
    const parsed = parseLoginParams(query(params));
    expect(parsed.mode).toBe('invalid');
    expect(parsed.reason).toContain(reason);
  });
});

describe('buildCallbackUrl', () => {
  it('puts token and state only in the fragment and keeps redirect_uri verbatim', () => {
    const redirectUri = `${CALLBACK}?tenant=demo`;
    const url = buildCallbackUrl(redirectUri, 'header.payload.signature', 'a b&c=d/é');
    expect(url.startsWith(`${redirectUri}#`)).toBe(true);

    const parsed = new URL(url);
    expect(parsed.search).toBe('?tenant=demo'); // nothing added to what servers receive
    const fragment = new URLSearchParams(parsed.hash.slice(1));
    expect(fragment.get('token')).toBe('header.payload.signature');
    expect(fragment.get('state')).toBe('a b&c=d/é');
  });
});
