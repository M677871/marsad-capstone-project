import { Router } from 'express';
import { z } from 'zod';

import { assertCanRead, assertDirectorOf, requireAnyCredential } from '../utils/access.js';
import { assertUniversityExists, findSemesterOr404 } from '../utils/lookups.js';
import { dateFromString, dateToString, serializeSemester } from '../utils/serialize.js';
import { idParam, isoDate, nonEmpty, parse } from '../utils/validate.js';

const endNotBeforeStart = (body) =>
  body.start_date === undefined || body.end_date === undefined || body.end_date >= body.start_date;

const createSemesterSchema = z
  .object({
    university_id: z.uuid(),
    name: nonEmpty(100),
    start_date: isoDate,
    end_date: isoDate,
  })
  .refine(endNotBeforeStart, { message: 'end_date must not be before start_date', path: ['end_date'] });

const updateSemesterSchema = z
  .object({
    name: nonEmpty(100).optional(),
    start_date: isoDate.optional(),
    end_date: isoDate.optional(),
  })
  .refine((body) => Object.keys(body).length > 0, 'Provide at least one field to update');

const listQuerySchema = z.object({ university_id: z.uuid() });

export function semestersRoutes({ prisma }) {
  const router = Router();

  router.get('/semesters', async (req, res) => {
    requireAnyCredential(req);
    const { university_id } = parse(listQuerySchema, req.query);
    assertCanRead(req, university_id, ['director', 'instructor', 'student']);
    await assertUniversityExists(prisma, university_id);
    const semesters = await prisma.semester.findMany({
      where: { university_id },
      orderBy: { start_date: 'desc' },
    });
    res.json(semesters.map(serializeSemester));
  });

  router.post('/semesters', async (req, res) => {
    const body = parse(createSemesterSchema, req.body);
    assertDirectorOf(req, body.university_id);
    const semester = await prisma.semester.create({
      data: {
        university_id: body.university_id,
        name: body.name,
        start_date: dateFromString(body.start_date),
        end_date: dateFromString(body.end_date),
      },
    });
    res.status(201).json(serializeSemester(semester));
  });

  router.patch('/semesters/:id', async (req, res) => {
    const semesterId = idParam(req, 'id', 'Semester');
    requireAnyCredential(req);
    const existing = await findSemesterOr404(prisma, semesterId);
    assertDirectorOf(req, existing.university_id);
    const body = parse(updateSemesterSchema, req.body);

    const merged = {
      start_date: body.start_date ?? dateToString(existing.start_date),
      end_date: body.end_date ?? dateToString(existing.end_date),
    };
    parse(
      z.object({ start_date: isoDate, end_date: isoDate }).refine(endNotBeforeStart, {
        message: 'end_date must not be before start_date',
        path: ['end_date'],
      }),
      merged,
    );

    const semester = await prisma.semester.update({
      where: { id: semesterId },
      data: {
        ...(body.name !== undefined ? { name: body.name } : {}),
        ...(body.start_date !== undefined ? { start_date: dateFromString(body.start_date) } : {}),
        ...(body.end_date !== undefined ? { end_date: dateFromString(body.end_date) } : {}),
      },
    });
    res.json(serializeSemester(semester));
  });

  return router;
}
