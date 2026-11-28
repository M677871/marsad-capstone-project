// The hosted "Login with SIS" flow (IMPLEMENTATION_PLAN.md §6.2).
//
// A relying party (Marsad) sends the browser to /login?redirect_uri=…&state=…. After the user
// signs in, the SIS UI sends the browser back to redirect_uri#token=…&state=…:
//   * the token travels only in the URL fragment, which browsers never send to any server;
//   * state is echoed back unchanged so the relying party can reject forged callbacks;
//   * redirect_uri is passed verbatim to POST /auth/login, where the SIS API checks it against
//     ALLOWED_REDIRECT_URIS before it even looks at the credentials.
// The checks below only reject malformed requests early; the allowlist is enforced server-side.

export const MAX_STATE_LENGTH = 512;

const invalid = (reason) => ({ mode: 'invalid', reason });

export function parseLoginParams(search) {
  const params = new URLSearchParams(search);
  const redirectUri = params.get('redirect_uri');
  const state = params.get('state');

  if (redirectUri === null && state === null) return { mode: 'console' };
  if (!redirectUri) return invalid('it does not say where to return after sign-in');

  let url;
  try {
    url = new URL(redirectUri);
  } catch {
    return invalid('its return address is not a valid URL');
  }
  if (!['http:', 'https:'].includes(url.protocol)) {
    return invalid('its return address must use http or https');
  }
  if (url.hash || url.username || url.password) {
    return invalid('its return address must not contain a fragment or credentials');
  }
  if (!state) return invalid('it is missing its state value');
  if (state.length > MAX_STATE_LENGTH) return invalid('its state value is too long');

  return { mode: 'hosted', redirectUri, state, target: url.origin };
}

// redirect_uri is used exactly as received (it was validated to contain no fragment), so the
// callback lands on precisely the URI the SIS allowlist approved.
export function buildCallbackUrl(redirectUri, token, state) {
  return `${redirectUri}#${new URLSearchParams({ token, state }).toString()}`;
}
