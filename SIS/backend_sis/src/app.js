import path from 'node:path';
import { fileURLToPath } from 'node:url';

import cors from 'cors';
import express from 'express';
import helmet from 'helmet';

import { authenticate } from './middleware/authenticate.js';
import { errorHandler } from './middleware/errorHandler.js';
import { authRoutes } from './routes/auth.routes.js';
import { coursesRoutes } from './routes/courses.routes.js';
import { enrollmentsRoutes } from './routes/enrollments.routes.js';
import { instructorsRoutes } from './routes/instructors.routes.js';
import { sectionsRoutes } from './routes/sections.routes.js';
import { semestersRoutes } from './routes/semesters.routes.js';
import { studentsRoutes } from './routes/students.routes.js';
import { universitiesRoutes } from './routes/universities.routes.js';
import { HttpError } from './utils/errors.js';

const publicDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'public');

/**
 * Builds the SIS Express app. Dependencies are injected so tests can supply their own
 * config, Prisma client, and keypair.
 */
export function createApp({ config, prisma, keys }) {
  const app = express();
  app.disable('x-powered-by');

  // Cross-origin resource policy is relaxed so other origins (e.g. Marsad's header) can
  // render university logos served from /static.
  app.use(helmet({ crossOriginResourcePolicy: { policy: 'cross-origin' } }));
  app.use(cors({ origin: config.CORS_ORIGINS }));
  app.use(express.json({ limit: '100kb' }));
  app.use('/static', express.static(publicDir, { index: false }));

  app.get('/health', async (_req, res) => {
    await prisma.university.findFirst({ select: { id: true } });
    res.json({ status: 'ok' });
  });

  const deps = { config, prisma, keys };
  app.use(authenticate(deps));
  app.use(authRoutes(deps));
  app.use(universitiesRoutes(deps));
  app.use(semestersRoutes(deps));
  app.use(studentsRoutes(deps));
  app.use(instructorsRoutes(deps));
  app.use(coursesRoutes(deps));
  app.use(sectionsRoutes(deps));
  app.use(enrollmentsRoutes(deps));

  app.use((req, _res, next) => {
    next(new HttpError(404, 'not_found', `Route ${req.method} ${req.path} not found`));
  });
  app.use(errorHandler);

  return app;
}
