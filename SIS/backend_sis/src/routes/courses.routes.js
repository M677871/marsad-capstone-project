import { Router } from 'express';
import { z } from 'zod';

import { assertCanRead, assertDirectorOf, requireAnyCredential } from '../utils/access.js';
import { conflict } from '../utils/errors.js';
import {
  assertSectionReferences,
  assertUniversityExists,
  findCourseOr404,
} from '../utils/lookups.js';
import { serializeCourse, serializeSection } from '../utils/serialize.js';
import { idParam, nonEmpty, parse } from '../utils/validate.js';

const courseCode = z.string().trim().toUpperCase().pipe(z.string().min(1).max(30));

const createCourseSchema = z.object({
  course_code: courseCode,
  course_name: nonEmpty(),
});

const updateCourseSchema = z
  .object({
    course_code: courseCode.optional(),
    course_name: nonEmpty().optional(),
  })
  .refine((body) => Object.keys(body).length > 0, 'Provide at least one field to update');

const createSectionSchema = z.object({
  semester_id: z.uuid(),
  section_name: nonEmpty(30),
  instructor_id: z.uuid().nullable().optional(),
  room: z.string().trim().max(100).nullable().optional(),
});

const listSectionsQuery = z.object({ semester_id: z.uuid().optional() });

export function coursesRoutes({ prisma }) {
  const router = Router();

  router.get('/universities/:id/courses', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    requireAnyCredential(req);
    assertCanRead(req, universityId);
    await assertUniversityExists(prisma, universityId);
    const courses = await prisma.course.findMany({
      where: { university_id: universityId },
      orderBy: { course_code: 'asc' },
    });
    res.json(courses.map(serializeCourse));
  });

  router.post('/universities/:id/courses', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    assertDirectorOf(req, universityId);
    const body = parse(createCourseSchema, req.body);
    const course = await prisma.course.create({
      data: { university_id: universityId, ...body },
    });
    res.status(201).json(serializeCourse(course));
  });

  router.get('/courses/:id', async (req, res) => {
    const courseId = idParam(req, 'id', 'Course');
    requireAnyCredential(req);
    const course = await findCourseOr404(prisma, courseId);
    assertCanRead(req, course.university_id);
    res.json(serializeCourse(course));
  });

  router.patch('/courses/:id', async (req, res) => {
    const courseId = idParam(req, 'id', 'Course');
    requireAnyCredential(req);
    const existing = await findCourseOr404(prisma, courseId);
    assertDirectorOf(req, existing.university_id);
    const body = parse(updateCourseSchema, req.body);
    const course = await prisma.course.update({ where: { id: courseId }, data: body });
    res.json(serializeCourse(course));
  });

  router.delete('/courses/:id', async (req, res) => {
    const courseId = idParam(req, 'id', 'Course');
    requireAnyCredential(req);
    const existing = await findCourseOr404(prisma, courseId);
    assertDirectorOf(req, existing.university_id);
    const sectionCount = await prisma.courseSection.count({ where: { course_id: courseId } });
    if (sectionCount > 0) throw conflict('Delete this course’s sections first');
    await prisma.course.delete({ where: { id: courseId } });
    res.status(204).end();
  });

  router.get('/courses/:id/sections', async (req, res) => {
    const courseId = idParam(req, 'id', 'Course');
    requireAnyCredential(req);
    const course = await findCourseOr404(prisma, courseId);
    assertCanRead(req, course.university_id);
    const { semester_id } = parse(listSectionsQuery, req.query);
    const sections = await prisma.courseSection.findMany({
      where: { course_id: courseId, ...(semester_id ? { semester_id } : {}) },
      orderBy: { section_name: 'asc' },
    });
    res.json(sections.map(serializeSection));
  });

  router.post('/courses/:id/sections', async (req, res) => {
    const courseId = idParam(req, 'id', 'Course');
    requireAnyCredential(req);
    const course = await findCourseOr404(prisma, courseId);
    assertDirectorOf(req, course.university_id);
    const body = parse(createSectionSchema, req.body);
    await assertSectionReferences(prisma, course.university_id, body);
    const section = await prisma.courseSection.create({
      data: {
        course_id: courseId,
        semester_id: body.semester_id,
        section_name: body.section_name,
        instructor_id: body.instructor_id ?? null,
        room: body.room ?? null,
      },
    });
    res.status(201).json(serializeSection(section));
  });

  return router;
}
