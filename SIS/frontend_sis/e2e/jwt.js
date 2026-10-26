import { createPublicKey, verify } from 'node:crypto';

/** Verifies an RS256 JWT signature against a PEM public key and returns its claims. */
export function verifyRs256(token, publicKeyPem) {
  const [header, payload, signature] = token.split('.');
  if (JSON.parse(Buffer.from(header, 'base64url')).alg !== 'RS256') {
    throw new Error('Token is not RS256-signed');
  }
  const valid = verify(
    'RSA-SHA256',
    Buffer.from(`${header}.${payload}`),
    createPublicKey(publicKeyPem),
    Buffer.from(signature, 'base64url'),
  );
  if (!valid) throw new Error('Token signature does not verify with the SIS public key');
  return JSON.parse(Buffer.from(payload, 'base64url'));
}
