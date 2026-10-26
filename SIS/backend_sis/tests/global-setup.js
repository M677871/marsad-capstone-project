import { execSync } from 'node:child_process';
import fs from 'node:fs';

import dotenv from 'dotenv';

/**
 * Applies any pending migrations to the test database once per run. This is non-destructive;
 * each test file clears the tables it uses through the ORM (see helpers.resetDatabase).
 * If the test database's migration history ever diverges from the repo, reset it manually
 * with `DATABASE_URL=<test url> npx prisma migrate reset`.
 */
export default function setup() {
  if (!fs.existsSync('.env.test')) {
    throw new Error('Missing .env.test — copy .env.test.example and point it at the sis_test database.');
  }
  const { DATABASE_URL } = dotenv.parse(fs.readFileSync('.env.test'));
  const dbName = DATABASE_URL ? new URL(DATABASE_URL).pathname.slice(1) : '';
  if (!dbName.endsWith('_test')) {
    // Safety net: tests delete every row in the database they run against.
    throw new Error(`Refusing to run tests against "${dbName}": DATABASE_URL in .env.test must point at a *_test database.`);
  }

  execSync('npx prisma migrate deploy', {
    env: { ...process.env, DATABASE_URL },
    stdio: 'pipe',
  });
}
