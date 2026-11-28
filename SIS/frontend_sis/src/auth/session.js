// The SIS admin console session (directors only). sessionStorage: cleared when the tab closes.
// Hosted logins for Marsad never create a session here — that token belongs to Marsad.

const KEY = 'mock-sis.console-session';

export function loadSession() {
  try {
    const session = JSON.parse(sessionStorage.getItem(KEY));
    return typeof session?.token === 'string' ? session : null;
  } catch {
    return null;
  }
}

export function saveSession(session) {
  sessionStorage.setItem(KEY, JSON.stringify(session));
}

export function clearSession() {
  sessionStorage.removeItem(KEY);
}
