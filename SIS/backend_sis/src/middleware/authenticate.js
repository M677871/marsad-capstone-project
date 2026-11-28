import crypto from 'node:crypto';

import { verifyUserToken } from '../utils/jwt.js';

const digest = (value) => crypto.createHash('sha256').update(value, 'utf8').digest();

/**
 * Resolves who is calling, without rejecting anything by itself — routes decide what they need
 * via the helpers in utils/access.js. Populates:
 *   req.auth.service     true when a valid X-Service-Key was sent (i.e. the caller is Marsad)
 *   req.auth.user        { id, role, university_id } from a valid RS256 bearer token
 *   req.auth.problem     why a supplied credential was rejected (reported only if one is required)
 */
export function authenticate({ config, keys }) {
  const expectedServiceKey = digest(config.SERVICE_KEY);

  return (req, _res, next) => {
    req.auth = { service: false, user: null, problem: null };

    const serviceKey = req.get('x-service-key');
    if (serviceKey !== undefined) {
      // Hash both sides so the comparison is constant-time regardless of input length.
      if (crypto.timingSafeEqual(digest(serviceKey), expectedServiceKey)) {
        req.auth.service = true;
      } else {
        req.auth.problem = 'Invalid service key';
      }
    }

    const header = req.get('authorization');
    if (header !== undefined) {
      const match = /^Bearer\s+(\S+)$/i.exec(header);
      if (!match) {
        req.auth.problem = 'Malformed Authorization header';
      } else {
        try {
          req.auth.user = verifyUserToken(match[1], {
            publicKey: keys.publicKey,
            issuer: config.JWT_ISSUER,
          });
        } catch {
          req.auth.problem = 'Invalid or expired token';
        }
      }
    }

    next();
  };
}
