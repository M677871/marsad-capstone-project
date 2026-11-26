const KEY = 'mrsad.session';

export function loadSession() {
  try {
    const session = JSON.parse(sessionStorage.getItem(KEY));
    if (typeof session?.token !== 'string') return null;
    return session.kind === 'sis' || session.kind === 'admin' ? session : null;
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
