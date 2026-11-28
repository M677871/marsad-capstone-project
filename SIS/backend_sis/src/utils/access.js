import { forbidden, unauthorized } from './errors.js';

/** Requires a verified user token. */
export function requireUser(req) {
  if (!req.auth.user) throw unauthorized(req.auth.problem ?? 'Authentication required');
  return req.auth.user;
}

/** Requires some valid credential (Marsad's service key or a user token) before resource lookup. */
export function requireAnyCredential(req) {
  if (!req.auth.service && !req.auth.user) {
    throw unauthorized(req.auth.problem ?? 'Authentication required');
  }
}

/**
 * Read access to a university's data: Marsad (valid service key), or a signed-in user of that
 * university whose role is in `roles`.
 */
export function assertCanRead(req, universityId, roles = ['director']) {
  if (req.auth.service) return;
  const user = requireUser(req);
  if (user.university_id !== universityId || !roles.includes(user.role)) throw forbidden();
}

/**
 * Write access for the SIS admin UI: directors of that university only.
 * The service key never grants general write access — Marsad is read-only except for the
 * single drop endpoint, which has its own rule.
 */
export function assertDirectorOf(req, universityId) {
  const user = requireUser(req);
  if (user.role !== 'director' || user.university_id !== universityId) throw forbidden();
  return user;
}
