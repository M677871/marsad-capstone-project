import { Router } from 'express';
import { z } from 'zod';

import { assertCanRead, assertDirectorOf, requireAnyCredential } from '../utils/access.js';
import { conflict, notFound } from '../utils/errors.js';
import { assertSectionReferences, findSectionOr404 } from '../utils/lookups.js';
import { serializeSchedule, serializeSection, timeFromString } from '../utils/serialize.js';
import { idParam, nonEmpty, parse, timeOfDay } from '../utils/validate.js';

const updateSectionSchema = z
  .object({
    semester_id: z.uuid().optional(),
    section_name: nonEmpty(30).optional(),
    instructor_id: z.uuid().nullable().optional(),
    room: z.string().trim().max(100).nullable().optional(),
  })
  .refine((body) => Object.keys(body).length > 0, 'Provide at least one field to update');

const createScheduleSchema = z
  .object({
    day_of_week: z.enum(['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']),
    start_time: timeOfDay,
    end_time: timeOfDay,
  })
  .refine((body) => body.end_time > body.start_time, {
    message: 'end_time must be after start_time',
    path: ['end_time'],
  });

export function sectionsRoutes({ prisma }) {
  const router = Router();

  router.get('/sections/:id', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const section = await findSectionOr404(prisma, sectionId);
    assertCanRead(req, section.course.university_id);
    res.json(serializeSection(section));
  });

  router.patch('/sections/:id', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const existing = await findSectionOr404(prisma, sectionId);
    assertDirectorOf(req, existing.course.university_id);
    const body = parse(updateSectionSchema, req.body);
    await assertSectionReferences(prisma, existing.course.university_id, body);
    const section = await prisma.courseSection.update({ where: { id: sectionId }, data: body });
    res.json(serializeSection(section));
  });

  router.delete('/sections/:id', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const existing = await findSectionOr404(prisma, sectionId);
    assertDirectorOf(req, existing.course.university_id);
    const enrollmentCount = await prisma.sectionEnrollment.count({ where: { section_id: sectionId } });
    if (enrollmentCount > 0) throw conflict('This section has enrollment history and cannot be deleted');
    await prisma.courseSection.delete({ where: { id: sectionId } });
    res.status(204).end();
  });

  // The section's REGULAR weekly meeting time(s) — Marsad syncs this for attendance auto-detection.
  router.get('/sections/:id/schedule', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const section = await findSectionOr404(prisma, sectionId);
    assertCanRead(req, section.course.university_id);
    const rows = await prisma.sectionSchedule.findMany({
      where: { section_id: sectionId },
      orderBy: [{ day_of_week: 'asc' }, { start_time: 'asc' }],
    });
    res.json(rows.map(serializeSchedule));
  });

  router.post('/sections/:id/schedule', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const section = await findSectionOr404(prisma, sectionId);
    assertDirectorOf(req, section.course.university_id);
    const body = parse(createScheduleSchema, req.body);
    const row = await prisma.sectionSchedule.create({
      data: {
        section_id: sectionId,
        day_of_week: body.day_of_week,
        start_time: timeFromString(body.start_time),
        end_time: timeFromString(body.end_time),
      },
    });
    res.status(201).json(serializeSchedule(row));
  });

  router.delete('/sections/:id/schedule/:scheduleId', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    const scheduleId = idParam(req, 'scheduleId', 'Schedule entry');
    requireAnyCredential(req);
    const section = await findSectionOr404(prisma, sectionId);
    assertDirectorOf(req, section.course.university_id);
    const row = await prisma.sectionSchedule.findUnique({ where: { id: scheduleId } });
    if (!row || row.section_id !== sectionId) throw notFound('Schedule entry');
    await prisma.sectionSchedule.delete({ where: { id: scheduleId } });
    res.status(204).end();
  });

  return router;
}
