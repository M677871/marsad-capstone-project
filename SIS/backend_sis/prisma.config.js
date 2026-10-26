import 'dotenv/config';
import { defineConfig } from 'prisma/config';

export default defineConfig({
  schema: 'src/prisma/schema.prisma',
  migrations: {
    path: 'src/prisma/migrations',
    seed: 'node src/prisma/seed.js',
  },
  datasource: {
    // Read directly (not via prisma's env() helper) so `prisma generate` — run on npm install —
    // works before .env exists. Migrate/seed commands still fail clearly without it.
    url: process.env.DATABASE_URL,
  },
});
