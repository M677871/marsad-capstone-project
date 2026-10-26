import { generateKeyPairSync } from 'node:crypto';

import bcrypt from 'bcrypt';

import { createApp } from '../src/app.js';
import { loadConfig } from '../src/config.js';
import { createPrisma } from '../src/db.js';
import { signUserToken } from '../src/utils/jwt.js';
import { dateFromString, timeFromString } from '../src/utils/serialize.js';

export const SERVICE_KEY = 'test-service-key-0123456789abcdef0123456789abcdef';
export const REDIRECT_URI = 'http://localhost:5174/auth/callback';
export const PASSWORD = 'correct-horse-battery';

let cachedKeys;
function testKeys() {
  cachedKeys ??= generateKeyPairSync('rsa', {
    modulusLength: 2048,
    publicKeyEncoding: { type: 'spki', format: 'pem' },
    privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
  });
  return cachedKeys;
}

/** A real app wired to the real test database, with an ephemeral keypair. */
export function buildContext() {
  const config = loadConfig({
    NODE_ENV: 'test',
    DATABASE_URL: process.env.DATABASE_URL,
    SERVICE_KEY,
    ALLOWED_REDIRECT_URIS: REDIRECT_URI,
    CORS_ORIGINS: 'http://localhost:5173',
    BCRYPT_ROUNDS: '4',
  });
  const keys = testKeys();
  const prisma = createPrisma(config.DATABASE_URL);
  const app = createApp({ config, prisma, keys });
  return { config, keys, prisma, app };
}

export function tokenFor(ctx, user, overrides = {}) {
  return signUserToken(user, {
    privateKey: ctx.keys.privateKey,
    issuer: ctx.config.JWT_ISSUER,
    expiresInSeconds: 3600,
    ...overrides,
  });
}

export const bearer = (token) => ({ Authorization: `Bearer ${token}` });

export async function resetDatabase(prisma) {
  await prisma.sectionEnrollment.deleteMany();
  await prisma.sectionSchedule.deleteMany();
  await prisma.courseSection.deleteMany();
  await prisma.course.deleteMany();
  await prisma.student.deleteMany();
  await prisma.instructor.deleteMany();
  await prisma.director.deleteMany();
  await prisma.user.deleteMany();
  await prisma.semester.deleteMany();
  await prisma.university.deleteMany();
}

/**
 * Two universities. The main one has a director, an assigned and an unassigned instructor,
 * a course section with a schedule, and students in various enrollment states.
 */
export async function seedFixture(prisma) {
  const passwordHash = await bcrypt.hash(PASSWORD, 4);
  const university = await prisma.university.create({
    data: { name: 'Test University', logo_url: 'https://cdn.example/test-logo.png' },
  });
  const otherUniversity = await prisma.university.create({ data: { name: 'Other University' } });

  const semester = await prisma.semester.create({
    data: {
      university_id: university.id,
      name: 'Fall 2026',
      start_date: dateFromString('2026-09-14'),
      end_date: dateFromString('2026-12-31'),
    },
  });

  const makeUser = (universityId, email, role, profile, extra = {}) =>
    prisma.user.create({
      data: { university_id: universityId, email, password_hash: passwordHash, role, [role]: { create: profile }, ...extra },
      include: { [role]: true },
    });

  const director = await makeUser(university.id, 'director@test.example', 'director', { name: 'Dana Director' });
  const instructor = await makeUser(university.id, 'instructor@test.example', 'instructor', { name: 'Ian Instructor' }, { phone: '+96170000001' });
  const otherInstructor = await makeUser(university.id, 'other.instructor@test.example', 'instructor', { name: 'Olga Other' });
  const student1 = await makeUser(university.id, 'student1@test.example', 'student', { name: 'Sara One', student_number: 'S1' });
  const student2 = await makeUser(university.id, 'student2@test.example', 'student', { name: 'Karim Two', student_number: 'S2' });
  const droppedStudent = await makeUser(university.id, 'student3@test.example', 'student', { name: 'Maya Three', student_number: 'S3' });
  const inactiveStudent = await makeUser(university.id, 'inactive@test.example', 'student', { name: 'Ina Active', student_number: 'S4', status: 'inactive' });
  const outsider = await makeUser(otherUniversity.id, 'director@other.example', 'director', { name: 'Otto Outsider' });

  const course = await prisma.course.create({
    data: { university_id: university.id, course_code: 'CS401', course_name: 'Machine Learning' },
  });
  const section = await prisma.courseSection.create({
    data: {
      course_id: course.id,
      semester_id: semester.id,
      section_name: 'A',
      instructor_id: instructor.instructor.id,
      room: 'C105',
      schedule: {
        create: [{ day_of_week: 'Friday', start_time: timeFromString('08:00'), end_time: timeFromString('09:30') }],
      },
      enrollments: {
        create: [
          { student_id: student1.student.id },
          { student_id: student2.student.id },
          { student_id: droppedStudent.student.id, status: 'dropped', dropped_at: new Date() },
        ],
      },
    },
  });

  return {
    university, otherUniversity, semester, course, section,
    director, instructor, otherInstructor, student1, student2, droppedStudent, inactiveStudent, outsider,
  };
}
