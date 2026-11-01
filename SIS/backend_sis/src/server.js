import 'dotenv/config';

import { createApp } from './app.js';
import { loadConfig } from './config.js';
import { createPrisma } from './db.js';
import { loadKeyPair } from './utils/jwt.js';

const config = loadConfig();
const keys = loadKeyPair(config);
const prisma = createPrisma(config.DATABASE_URL);
const app = createApp({ config, prisma, keys });

if (config.ALLOWED_REDIRECT_URIS.length === 0) {
  console.warn('WARNING: ALLOWED_REDIRECT_URIS is empty — "Login with SIS" redirects will be rejected.');
}

const server = app.listen(config.PORT, () => {
  console.log(`Mock SIS API listening on http://localhost:${config.PORT}`);
});

async function shutdown(signal) {
  console.log(`${signal} received, shutting down`);
  server.close();
  await prisma.$disconnect();
  process.exit(0);
}
process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
