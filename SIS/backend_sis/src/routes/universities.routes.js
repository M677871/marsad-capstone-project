import { Router } from 'express';
import { z } from 'zod';

import { assertCanRead, assertDirectorOf, requireAnyCredential } from '../utils/access.js';
import { assertUniversityExists } from '../utils/lookups.js';
import { serializeUniversity } from '../utils/serialize.js';
import { idParam, nonEmpty, parse } from '../utils/validate.js';

const updateUniversitySchema = z
  .object({
    name: nonEmpty().optional(),
    logo_url: z.url().max(2048).nullable().optional(),
  })
  .refine((body) => Object.keys(body).length > 0, 'Provide at least one field to update');

export function universitiesRoutes({ prisma }) {
  const router = Router();

  // Includes logo_url — what Marsad's header renders dynamically (spec §7).
  router.get('/universities/:id', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    requireAnyCredential(req);
    assertCanRead(req, universityId, ['director', 'instructor', 'student']);
    const university = await assertUniversityExists(prisma, universityId);
    res.json(serializeUniversity(university));
  });

  router.patch('/universities/:id', async (req, res) => {
    const universityId = idParam(req, 'id', 'University');
    assertDirectorOf(req, universityId);
    const body = parse(updateUniversitySchema, req.body);
    await assertUniversityExists(prisma, universityId);
    const university = await prisma.university.update({ where: { id: universityId }, data: body });
    res.json(serializeUniversity(university));
  });

  return router;
}
