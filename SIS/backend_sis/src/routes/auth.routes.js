import bcrypt from 'bcrypt';
import { Router } from 'express';
import { z } from 'zod';

import { requireUser } from '../utils/access.js';
import { HttpError, unauthorized } from '../utils/errors.js';
import { signUserToken } from '../utils/jwt.js';
import { serializeUniversity } from '../utils/serialize.js';
import { parse } from '../utils/validate.js';

const loginSchema = z.object({
  email: z.string().trim().toLowerCase().pipe(z.email()),
  password: z.string().min(1).max(128),
  redirect_uri: z.string().max(2048).optional(),
});

function serializeProfile(user) {
  if (user.student) {
    const { id, name, student_number, status } = user.student;
    return { id, name, student_number, status };
  }
  if (user.instructor) {
    const { id, name } = user.instructor;
    return { id, name };
  }
  if (user.director) {
    const { id, name, department } = user.director;
    return { id, name, department };
  }
  return null;
}

/** Spec §3.4 — federated login for university-scoped users (director, instructor, student). */
export function authRoutes({ prisma, config, keys }) {
  const router = Router();

  // Compared against when the email is unknown so response timing doesn't reveal which accounts exist.
  const dummyHash = bcrypt.hashSync('timing-equaliser', config.BCRYPT_ROUNDS);

  router.post('/auth/login', async (req, res) => {
    const body = parse(loginSchema, req.body);

    // Checked before credentials: a token must never be handed to a non-allowlisted redirect.
    if (body.redirect_uri !== undefined && !config.ALLOWED_REDIRECT_URIS.includes(body.redirect_uri)) {
      throw new HttpError(400, 'invalid_redirect_uri', 'redirect_uri is not an allowed login redirect');
    }

    const user = await prisma.user.findUnique({
      where: { email: body.email },
      include: { student: true },
    });
    const passwordMatches = await bcrypt.compare(body.password, user?.password_hash ?? dummyHash);
    if (!user || !passwordMatches) {
      throw new HttpError(401, 'invalid_credentials', 'Invalid email or password');
    }
    if (user.student && user.student.status !== 'active') {
      throw new HttpError(403, 'account_inactive', 'This student account is inactive');
    }

    const token = signUserToken(user, {
      privateKey: keys.privateKey,
      issuer: config.JWT_ISSUER,
      expiresInSeconds: config.JWT_EXPIRES_IN_SECONDS,
    });
    res.json({
      token,
      user: { id: user.id, role: user.role, university_id: user.university_id },
    });
  });

  router.get('/auth/public-key', (_req, res) => {
    res.json({ publicKey: keys.publicKey });
  });

  router.get('/auth/me', async (req, res) => {
    const authUser = requireUser(req);
    const user = await prisma.user.findUnique({
      where: { id: authUser.id },
      include: { student: true, instructor: true, director: true, university: true },
    });
    if (!user) throw unauthorized('User no longer exists');
    res.json({
      user: {
        id: user.id,
        email: user.email,
        role: user.role,
        university_id: user.university_id,
        phone: user.phone,
      },
      profile: serializeProfile(user),
      university: serializeUniversity(user.university),
    });
  });

  return router;
}
