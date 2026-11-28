import 'dotenv/config';

import { createPrisma } from '../src/db.js';

const DOMAIN = 'demo-university.example';
const dryRun = process.argv.includes('--dry-run');

const instructors = [
  { from: `ahmad.khalil@${DOMAIN}`, to: `charbel.fakhri@${DOMAIN}`, name: 'Dr. Charbel Fakhri' },
  { from: `rana.saab@${DOMAIN}`, to: `hamid.eldebs@${DOMAIN}`, name: 'Dr. Hamid El Debs' },
];
const director = { email: `director@${DOMAIN}`, name: 'Amine Bitar' };

const prisma = createPrisma(process.env.DATABASE_URL);
try {
  await prisma.$transaction(async (tx) => {
    for (const { from, to, name } of instructors) {
      const current = await tx.user.findUnique({ where: { email: from }, include: { instructor: true } });
      if (!current) {
        const done = await tx.user.findUnique({ where: { email: to }, include: { instructor: true } });
        console.log(done ? `already renamed: ${to}` : `not found: ${from} (nothing to rename)`);
        continue;
      }
      console.log(`${dryRun ? 'would rename' : 'renaming'} ${from} -> ${to} (${name})`);
      if (!dryRun) {
        await tx.user.update({
          where: { id: current.id },
          data: { email: to, instructor: { update: { name } } },
        });
      }
    }
    const head = await tx.user.findUnique({ where: { email: director.email }, include: { director: true } });
    if (!head?.director) {
      console.log(`not found: ${director.email} (nothing to rename)`);
    } else if (head.director.name === director.name) {
      console.log(`already renamed: director ${director.name}`);
    } else {
      console.log(`${dryRun ? 'would rename' : 'renaming'} director -> ${director.name}`);
      if (!dryRun) {
        await tx.director.update({ where: { id: head.director.id }, data: { name: director.name } });
      }
    }
  });
  console.log(dryRun ? 'Dry run: nothing was changed.' : 'Done. Marsad picks up the new names at its next SIS sync.');
} finally {
  await prisma.$disconnect();
}
