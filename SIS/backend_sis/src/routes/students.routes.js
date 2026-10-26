import bcrypt from 'bcrypt';
import { Router } from 'express';
import { z } from 'zod';

import { assertCanRead, assertDirectorOf, requireAnyCredential } from '../utils/access.js';
import {
  assertStudentNumberFree,
  assertUniversityExists,
  findStudentOr404,
} from '../utils/lookups.js';
import { serializeStudent } from '../utils/serialize.js';
import { e164Phone, idParam, nonEmpty, parse, password } from '../utils/validate.js';

const email = z.string().trim().toLowerCase().pipe(z.email());
const status = z.enum(['active', 'inactive']);

const createStudentSchema = z.object({
  name: nonEmpty(),
  student_number: nonEmpty(50),
  email,
  password,
  phone: e164Phone.nullable().optional(),
  status: status.optional(),
});

const updateStudentSchema = z
  .object({
    name: nonEmpty().optional(),
    student_number: nonEmpty(50).optional(),
    email: email.optional(),
    password: password.optional(),
    phone: e164Phone.nullable().optional(),
    status: status.optional(),
  })
  .refine((body) => Object.keys(body).length > 0, 'Provide at least one field to update');

export function studentsRoutes({ prisma, config }) {
  const router = Router();

  router.get('/universities/:id/students', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    requireAnyCredential(req);
    assertCanRead(req, universityId);
    await assertUniversityExists(prisma, universityId);
    const students = await prisma.student.findMany({
      where: { user: { university_id: universityId } },
      include: { user: true },
      orderBy: [{ name: 'asc' }, { student_number: 'asc' }],
    });
    res.json(students.map(serializeStudent));
  });

  router.post('/universities/:id/students', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    assertDirectorOf(req, universityId);
    const body = parse(createStudentSchema, req.body);
    await assertStudentNumberFree(prisma, universityId, body.student_number);

    const student = await prisma.student.create({
      data: {
        name: body.name,
        student_number: body.student_number,
        status: body.status ?? 'active',
        user: {
          create: {
            university_id: universityId,
            email: body.email,
            password_hash: await bcrypt.hash(body.password, config.BCRYPT_ROUNDS),
            role: 'student',
            phone: body.phone ?? null,
          },
        },
      },
      include: { user: true },
    });
    res.status(201).json(serializeStudent(student));
  });

  router.get('/students/:id', async (req, res) => {
    const studentId = idParam(req, 'id', 'Student');
    requireAnyCredential(req);
    const student = await findStudentOr404(prisma, studentId);
    assertCanRead(req, student.user.university_id);
    res.json(serializeStudent(student));
  });

  router.patch('/students/:id', async (req, res) => {
    const studentId = idParam(req, 'id', 'Student');
    requireAnyCredential(req);
    const existing = await findStudentOr404(prisma, studentId);
    const universityId = existing.user.university_id;
    assertDirectorOf(req, universityId);
    const body = parse(updateStudentSchema, req.body);
    if (body.student_number !== undefined) {
      await assertStudentNumberFree(prisma, universityId, body.student_number, studentId);
    }

    const userData = {
      ...(body.email !== undefined ? { email: body.email } : {}),
      ...(body.phone !== undefined ? { phone: body.phone } : {}),
      ...(body.password !== undefined
        ? { password_hash: await bcrypt.hash(body.password, config.BCRYPT_ROUNDS) }
        : {}),
    };
    const student = await prisma.student.update({
      where: { id: studentId },
      data: {
        ...(body.name !== undefined ? { name: body.name } : {}),
        ...(body.student_number !== undefined ? { student_number: body.student_number } : {}),
        ...(body.status !== undefined ? { status: body.status } : {}),
        ...(Object.keys(userData).length ? { user: { update: userData } } : {}),
      },
      include: { user: true },
    });
    res.json(serializeStudent(student));
  });

  return router;
}
