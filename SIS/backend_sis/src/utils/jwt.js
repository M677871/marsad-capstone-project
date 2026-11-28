import fs from 'node:fs';
import path from 'node:path';
import jwt from 'jsonwebtoken';

import { SIS_AUDIENCE, TOKEN_AUDIENCES } from '../config.js';

const ALGORITHM = 'RS256';

function readKey(filePath, label) {
  const resolved = path.resolve(filePath);
  if (!fs.existsSync(resolved)) {
    throw new Error(
      `RS256 ${label} key not found at ${resolved}. Run \`npm run keys:generate\` first.`,
    );
  }
  return fs.readFileSync(resolved, 'utf8');
}

/** Loads the RS256 keypair from disk. The private key never leaves this service. */
export function loadKeyPair(config) {
  return {
    privateKey: readKey(config.JWT_PRIVATE_KEY_PATH, 'private'),
    publicKey: readKey(config.JWT_PUBLIC_KEY_PATH, 'public'),
  };
}

/**
 * Signs the federated login token Marsad relies on (spec §3.4):
 * claims user_id, role, university_id; RS256; issuer + audiences + expiry.
 */
export function signUserToken(user, { privateKey, issuer, expiresInSeconds }) {
  return jwt.sign(
    { user_id: user.id, role: user.role, university_id: user.university_id },
    privateKey,
    {
      algorithm: ALGORITHM,
      subject: user.id,
      issuer,
      audience: TOKEN_AUDIENCES,
      expiresIn: expiresInSeconds,
    },
  );
}

/** Verifies a token for use against the SIS API. Only RS256 is accepted. */
export function verifyUserToken(token, { publicKey, issuer }) {
  const payload = jwt.verify(token, publicKey, {
    algorithms: [ALGORITHM],
    issuer,
    audience: SIS_AUDIENCE,
  });
  return {
    id: payload.user_id,
    role: payload.role,
    university_id: payload.university_id,
  };
}
