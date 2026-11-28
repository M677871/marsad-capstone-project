import { Router } from 'express';
import { z } from 'zod';

import {
  assertCanRead,
  assertDirectorOf,
  requireAnyCredential,
  requireUser,
} from '../utils/access.js';
import { badRequest, forbidden, notFound } from '../utils/errors.js';
import { findSectionOr404 } from '../utils/lookups.js';
import { serializeEnrollment } from '../utils/serialize.js';
import { idParam, parse } from '../utils/validate.js';

const enrollSchema = z.object({ student_id: z.uuid() });

export function enrollmentsRoutes({ prisma }) {
  const router = Router();

  // Spec §3.5 — the list of currently enrolled student_ids.
  router.get('/sections/:id/roster', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const section = await findSectionOr404(prisma, sectionId);
    assertCanRead(req, section.course.university_id);
    const enrollments = await prisma.sectionEnrollment.findMany({
      where: { section_id: sectionId, status: 'enrolled' },
      select: { student_id: true },
      orderBy: { enrolled_at: 'asc' },
    });
    res.json(enrollments.map((e) => e.student_id));
  });

  // Full enrollment records including drops — used by the SIS admin UI and Marsad's sync.
  router.get('/sections/:id/enrollments', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const section = await findSectionOr404(prisma, sectionId);
    assertCanRead(req, section.course.university_id);
    const enrollments = await prisma.sectionEnrollment.findMany({
      where: { section_id: sectionId },
      orderBy: { enrolled_at: 'asc' },
    });
    res.json(enrollments.map(serializeEnrollment));
  });

  // Director enrolls (or re-enrolls a previously dropped) student. Idempotent.
  router.post('/sections/:id/roster', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    requireAnyCredential(req);
    const section = await findSectionOr404(prisma, sectionId);
    const universityId = section.course.university_id;
    assertDirectorOf(req, universityId);
    const { student_id } = parse(enrollSchema, req.body);

    const student = await prisma.student.findUnique({ where: { id: student_id }, include: { user: true } });
    if (!student || student.user.university_id !== universityId) {
      throw badRequest('Request validation failed', [
        { path: 'student_id', message: 'Student not found in this university' },
      ]);
    }

    const existing = await prisma.sectionEnrollment.findUnique({
      where: { student_id_section_id: { student_id, section_id: sectionId } },
    });
    if (existing?.status === 'enrolled') {
      return res.json(serializeEnrollment(existing));
    }
    if (existing) {
      const reEnrolled = await prisma.sectionEnrollment.update({
        where: { id: existing.id },
        data: { status: 'enrolled', dropped_at: null, enrolled_at: new Date() },
      });
      return res.json(serializeEnrollment(reEnrolled));
    }
    const created = await prisma.sectionEnrollment.create({
      data: { student_id, section_id: sectionId },
    });
    res.status(201).json(serializeEnrollment(created));
  });

  /**
   * Spec §3.5 — the ONLY write operation Marsad may call against the SIS (drop decision, §4.6).
   * Marks the enrollment status="dropped". Idempotent: an already-dropped enrollment returns 200.
   *
   * Authorization (always requires the acting user's token):
   *   - a director of the section's university (SIS admin UI, or via Marsad), or
   *   - the instructor assigned to this section, only together with Marsad's service key —
   *     instructors have no direct write access to the SIS otherwise.
   */
  router.delete('/sections/:id/roster/:studentId', async (req, res) => {
    const sectionId = idParam(req, 'id', 'Section');
    const studentId = idParam(req, 'studentId', 'Student');
    const user = requireUser(req);
    const section = await findSectionOr404(prisma, sectionId);

    if (user.university_id !== section.course.university_id) throw forbidden();
    if (user.role === 'instructor') {
      if (!req.auth.service) {
        throw forbidden('Instructors can only drop students through Marsad');
      }
      const instructor = await prisma.instructor.findUnique({ where: { user_id: user.id } });
      if (!instructor || section.instructor_id !== instructor.id) {
        throw forbidden('You are not the instructor assigned to this section');
      }
    } else if (user.role !== 'director') {
      throw forbidden();
    }

    const enrollment = await prisma.sectionEnrollment.findUnique({
      where: { student_id_section_id: { student_id: studentId, section_id: sectionId } },
    });
    if (!enrollment) throw notFound('Enrollment');

    if (enrollment.status !== 'dropped') {
      await prisma.sectionEnrollment.update({
        where: { id: enrollment.id },
        data: { status: 'dropped', dropped_at: new Date() },
      });
    }
    res.json({ success: true });
  });

  return router;
}
