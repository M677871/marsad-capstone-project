// Creates a university and its first director account — the bootstrap step before a director
// can manage the university in the SIS admin UI.
//
// Usage (password via env var so it never lands in shell history):
//   DIRECTOR_PASSWORD='...' node scripts/create-university.js \
//     --name "Example University" --director-name "Jane Doe" \
//     --director-email jane@example.edu [--department "CS"] [--logo-url https://...]
import 'dotenv/config';
import { parseArgs } from 'node:util';

import bcrypt from 'bcrypt';
import { z } from 'zod';

import { createPrisma } from '../src/db.js';

const { values } = parseArgs({
  options: {
    name: { type: 'string' },
    'logo-url': { type: 'string' },
    'director-name': { type: 'string' },
    'director-email': { type: 'string' },
    department: { type: 'string' },
  },
});

const input = z
  .object({
    name: z.string().trim().min(1),
    logoUrl: z.url().optional(),
    directorName: z.string().trim().min(1),
    directorEmail: z.string().trim().toLowerCase().pipe(z.email()),
    department: z.string().trim().optional(),
    password: z.string().min(8, 'DIRECTOR_PASSWORD must be at least 8 characters'),
  })
  .safeParse({
    name: values.name,
    logoUrl: values['logo-url'],
    directorName: values['director-name'],
    directorEmail: values['director-email'],
    department: values.department,
    password: process.env.DIRECTOR_PASSWORD,
  });

if (!input.success) {
  console.error('Invalid input:');
  for (const issue of input.error.issues) console.error(`  - ${issue.path.join('.')}: ${issue.message}`);
  process.exit(1);
}

const data = input.data;
const prisma = createPrisma(process.env.DATABASE_URL);
try {
  const rounds = Number(process.env.BCRYPT_ROUNDS ?? 12);
  const university = await prisma.university.create({
    data: {
      name: data.name,
      logo_url: data.logoUrl ?? null,
      users: {
        create: {
          email: data.directorEmail,
          password_hash: await bcrypt.hash(data.password, rounds),
          role: 'director',
          director: { create: { name: data.directorName, department: data.department ?? null } },
        },
      },
    },
  });
  console.log(`Created university "${university.name}" (${university.id}) with director ${data.directorEmail}`);
} finally {
  await prisma.$disconnect();
}
