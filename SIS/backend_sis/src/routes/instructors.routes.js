import bcrypt from 'bcrypt';
import { Router } from 'express';
import { z } from 'zod';

import { assertCanRead, assertDirectorOf, requireAnyCredential } from '../utils/access.js';
import { assertUniversityExists, findInstructorOr404 } from '../utils/lookups.js';
import { serializeInstructor } from '../utils/serialize.js';
import { e164Phone, idParam, nonEmpty, parse, password } from '../utils/validate.js';

const email = z.string().trim().toLowerCase().pipe(z.email());

const createInstructorSchema = z.object({
  name: nonEmpty(),
  email,
  password,
  phone: e164Phone.nullable().optional(),
});

const updateInstructorSchema = z
  .object({
    name: nonEmpty().optional(),
    email: email.optional(),
    password: password.optional(),
    phone: e164Phone.nullable().optional(),
  })
  .refine((body) => Object.keys(body).length > 0, 'Provide at least one field to update');

export function instructorsRoutes({ prisma, config }) {
  const router = Router();

  router.get('/universities/:id/instructors', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    requireAnyCredential(req);
    assertCanRead(req, universityId);
    await assertUniversityExists(prisma, universityId);
    const instructors = await prisma.instructor.findMany({
      where: { user: { university_id: universityId } },
      include: { user: true },
      orderBy: { name: 'asc' },
    });
    res.json(instructors.map(serializeInstructor));
  });

  router.post('/universities/:id/instructors', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    assertDirectorOf(req, universityId);
    const body = parse(createInstructorSchema, req.body);
    const instructor = await prisma.instructor.create({
      data: {
        name: body.name,
        user: {
          create: {
            university_id: universityId,
            email: body.email,
            password_hash: await bcrypt.hash(body.password, config.BCRYPT_ROUNDS),
            role: 'instructor',
            phone: body.phone ?? null,
          },
        },
      },
      include: { user: true },
    });
    res.status(201).json(serializeInstructor(instructor));
  });

  router.get('/instructors/:id', async (req, res) => {
    const instructorId = idParam(req, 'id', 'Instructor');
    requireAnyCredential(req);
    const instructor = await findInstructorOr404(prisma, instructorId);
    assertCanRead(req, instructor.user.university_id);
    res.json(serializeInstructor(instructor));
  });

  router.patch('/instructors/:id', async (req, res) => {
    const instructorId = idParam(req, 'id', 'Instructor');
    requireAnyCredential(req);
    const existing = await findInstructorOr404(prisma, instructorId);
    assertDirectorOf(req, existing.user.university_id);
    const body = parse(updateInstructorSchema, req.body);

    const userData = {
      ...(body.email !== undefined ? { email: body.email } : {}),
      ...(body.phone !== undefined ? { phone: body.phone } : {}),
      ...(body.password !== undefined
        ? { password_hash: await bcrypt.hash(body.password, config.BCRYPT_ROUNDS) }
        : {}),
    };
    const instructor = await prisma.instructor.update({
      where: { id: instructorId },
      data: {
        ...(body.name !== undefined ? { name: body.name } : {}),
        ...(Object.keys(userData).length ? { user: { update: userData } } : {}),
      },
      include: { user: true },
    });
    res.json(serializeInstructor(instructor));
  });

  // The sections formally assigned to an instructor — the basis of Marsad's instructor scoping.
  router.get('/instructors/:id/assigned-sections', async (req, res) => {
    const instructorId = idParam(req, 'id', 'Instructor');
    requireAnyCredential(req);
    const instructor = await findInstructorOr404(prisma, instructorId);
    // Readable by Marsad, the university's directors, and the instructor themself.
    if (req.auth.user?.id !== instructor.user_id) assertCanRead(req, instructor.user.university_id);

    const sections = await prisma.courseSection.findMany({
      where: { instructor_id: instructorId },
      include: { course: true, semester: true },
      orderBy: [{ semester: { start_date: 'desc' } }, { course: { course_code: 'asc' } }, { section_name: 'asc' }],
    });
    res.json(
      sections.map((s) => ({
        id: s.id,
        course_id: s.course_id,
        course_code: s.course.course_code,
        course_name: s.course.course_name,
        semester_id: s.semester_id,
        semester_name: s.semester.name,
        section_name: s.section_name,
        instructor_id: s.instructor_id,
        room: s.room,
      })),
    );
  });

  return router;
}
