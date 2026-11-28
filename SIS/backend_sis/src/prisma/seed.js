// DEVELOPMENT FIXTURE DATA ONLY — a small, realistic university for local development and demos.
// All accounts share SEED_PASSWORD (from .env, never committed). Emails use the reserved
// `.example` TLD and phones are left empty so no real person can ever be messaged; set real
// test numbers through the SIS admin UI when verifying WhatsApp delivery.
//
// Run: npm run db:seed   (skips if the demo university already exists)
import 'dotenv/config';

import bcrypt from 'bcrypt';

import { createPrisma } from '../db.js';
import { dateFromString, timeFromString } from '../utils/serialize.js';

const UNIVERSITY_NAME = 'Demo University';
const DOMAIN = 'demo-university.example';

const password = process.env.SEED_PASSWORD;
if (!password || password.length < 8) {
  console.error('Set SEED_PASSWORD (at least 8 characters) in .env before seeding.');
  process.exit(1);
}
const baseUrl = process.env.PUBLIC_BASE_URL ?? 'http://localhost:4000';
const rounds = Number(process.env.BCRYPT_ROUNDS ?? 12);

const prisma = createPrisma(process.env.DATABASE_URL);

const students = [
  ['Sara Nassar', 'S2026001'],
  ['Karim Aoun', 'S2026002'],
  ['Maya Fares', 'S2026003'],
  ['Omar Chami', 'S2026004'],
  ['Lea Mansour', 'S2026005'],
  ['Jad Karam', 'S2026006'],
  ['Nour Hajj', 'S2026007'],
  ['Tarek Salem', 'S2026008'],
];

const emailFor = (name) => `${name.toLowerCase().replace(/[^a-z]+/g, '.')}@${DOMAIN}`;

try {
  const existing = await prisma.university.findFirst({ where: { name: UNIVERSITY_NAME } });
  if (existing) {
    console.log(`"${UNIVERSITY_NAME}" already exists (${existing.id}); nothing to seed.`);
    process.exit(0);
  }

  const passwordHash = await bcrypt.hash(password, rounds);

  const result = await prisma.$transaction(async (tx) => {
    const university = await tx.university.create({
      data: { name: UNIVERSITY_NAME, logo_url: `${baseUrl}/static/logos/demo-university.svg` },
    });
    const uid = university.id;

    const semester = await tx.semester.create({
      data: {
        university_id: uid,
        name: 'Fall 2026',
        start_date: dateFromString('2026-09-14'),
        end_date: dateFromString('2026-12-31'),
      },
    });

    const user = (email, role, profile) => ({
      university_id: uid,
      email,
      password_hash: passwordHash,
      role,
      [role]: { create: profile },
    });

    await tx.user.create({
      data: user(`director@${DOMAIN}`, 'director', {
        name: 'Amine Bitar',
        department: 'Computer Science and Information Systems',
      }),
    });
    const charbel = await tx.user.create({
      data: user(`charbel.fakhri@${DOMAIN}`, 'instructor', { name: 'Dr. Charbel Fakhri' }),
      include: { instructor: true },
    });
    const hamid = await tx.user.create({
      data: user(`hamid.eldebs@${DOMAIN}`, 'instructor', { name: 'Dr. Hamid El Debs' }),
      include: { instructor: true },
    });

    const studentRecords = [];
    for (const [name, studentNumber] of students) {
      const created = await tx.user.create({
        data: user(emailFor(name), 'student', { name, student_number: studentNumber }),
        include: { student: true },
      });
      studentRecords.push(created.student);
    }

    const course = (course_code, course_name) =>
      tx.course.create({ data: { university_id: uid, course_code, course_name } });
    const csis222 = await course('CSIS222', 'Data Structures');
    const cs401 = await course('CS401', 'Machine Learning');
    const csis290 = await course('CSIS290', 'Senior Project');

    const section = async (courseId, section_name, instructorId, room, meetings, studentIdx) => {
      const created = await tx.courseSection.create({
        data: {
          course_id: courseId,
          semester_id: semester.id,
          section_name,
          instructor_id: instructorId,
          room,
          schedule: {
            create: meetings.map(([day_of_week, start, end]) => ({
              day_of_week,
              start_time: timeFromString(start),
              end_time: timeFromString(end),
            })),
          },
          enrollments: {
            create: studentIdx.map((i) => ({ student_id: studentRecords[i].id })),
          },
        },
      });
      return created;
    };

    // Sections A and B of CSIS222 meet at the same time with the same instructor, which
    // exercises Marsad's combined-session handling (spec §4.4).
    await section(csis222.id, 'A', charbel.instructor.id, 'B201',
      [['Monday', '08:00', '09:30'], ['Friday', '08:00', '09:30']], [0, 1, 2, 3]);
    await section(csis222.id, 'B', charbel.instructor.id, 'B202',
      [['Monday', '08:00', '09:30'], ['Friday', '08:00', '09:30']], [4, 5, 6, 7]);
    await section(cs401.id, 'A', charbel.instructor.id, 'C105',
      [['Tuesday', '11:00', '12:30'], ['Thursday', '11:00', '12:30']], [0, 1, 4, 5]);
    await section(csis290.id, 'A', hamid.instructor.id, 'Lab 3',
      [['Wednesday', '14:00', '15:30']], [2, 3, 6, 7]);

    return university;
  });

  console.log(`Seeded "${result.name}" (${result.id}).`);
  console.log(`Accounts (password = SEED_PASSWORD from .env):`);
  console.log(`  director:    director@${DOMAIN}`);
  console.log(`  instructors: charbel.fakhri@${DOMAIN}, hamid.eldebs@${DOMAIN}`);
  console.log(`  students:    ${students.map(([name]) => emailFor(name)).join(', ')}`);
} finally {
  await prisma.$disconnect();
}
