// Generates the RS256 keypair used to sign SIS login tokens (spec §3.4).
// keys/private.pem must never be committed (gitignored); keys/public.pem is served at
// GET /auth/public-key for Marsad to verify tokens.
import { generateKeyPairSync } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const keysDir = path.resolve('keys');
const privatePath = path.join(keysDir, 'private.pem');
const publicPath = path.join(keysDir, 'public.pem');
const force = process.argv.includes('--force');

if (!force && (fs.existsSync(privatePath) || fs.existsSync(publicPath))) {
  console.error(
    `Keys already exist in ${keysDir}. Re-run with --force to replace them ` +
      '(this invalidates every token issued so far).',
  );
  process.exit(1);
}

const { privateKey, publicKey } = generateKeyPairSync('rsa', {
  modulusLength: 2048,
  publicKeyEncoding: { type: 'spki', format: 'pem' },
  privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
});

fs.mkdirSync(keysDir, { recursive: true });
fs.writeFileSync(privatePath, privateKey, { mode: 0o600 });
fs.writeFileSync(publicPath, publicKey, { mode: 0o644 });
console.log(`Wrote ${privatePath} and ${publicPath}`);
