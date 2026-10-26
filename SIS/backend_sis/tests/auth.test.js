import jwt from 'jsonwebtoken';
import request from 'supertest';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

import { PASSWORD, REDIRECT_URI, bearer, buildContext, resetDatabase, seedFixture, tokenFor } from './helpers.js';

const ctx = buildContext();
let fx;

beforeAll(async () => {
  await resetDatabase(ctx.prisma);
  fx = await seedFixture(ctx.prisma);
});
afterAll(() => ctx.prisma.$disconnect());

describe('POST /auth/login', () => {
  it('issues an RS256 token that verifies with the published public key and carries the spec claims', async () => {
    const res = await request(ctx.app)
      .post('/auth/login')
      .send({ email: 'Instructor@Test.example', password: PASSWORD });

    expect(res.status).toBe(200);
    expect(res.body.user).toEqual({
      id: fx.instructor.id,
      role: 'instructor',
      university_id: fx.university.id,
    });

    const { body: keyBody } = await request(ctx.app).get('/auth/public-key');
    expect(keyBody.publicKey).toContain('BEGIN PUBLIC KEY');

    // Verify exactly the way Mrsad will: RS256 only, issuer and the "mrsad" audience.
    const claims = jwt.verify(res.body.token, keyBody.publicKey, {
      algorithms: ['RS256'],
      issuer: 'mrsad-mock-sis',
      audience: 'mrsad',
    });
    expect(claims).toMatchObject({
      sub: fx.instructor.id,
      user_id: fx.instructor.id,
      role: 'instructor',
      university_id: fx.university.id,
    });
    expect(jwt.decode(res.body.token, { complete: true }).header.alg).toBe('RS256');
    expect(claims.exp - claims.iat).toBe(ctx.config.JWT_EXPIRES_IN_SECONDS);
  });

  it('rejects a wrong password and an unknown email with the same 401', async () => {
    const wrong = await request(ctx.app).post('/auth/login').send({ email: 'instructor@test.example', password: 'nope-nope' });
    const unknown = await request(ctx.app).post('/auth/login').send({ email: 'ghost@test.example', password: PASSWORD });
    expect(wrong.status).toBe(401);
    expect(unknown.status).toBe(401);
    expect(wrong.body).toEqual(unknown.body);
    expect(wrong.body.token).toBeUndefined();
  });

  it('accepts an allowlisted redirect_uri and rejects any other before checking credentials', async () => {
    const ok = await request(ctx.app).post('/auth/login').send({ email: 'student1@test.example', password: PASSWORD, redirect_uri: REDIRECT_URI });
    expect(ok.status).toBe(200);

    const evil = await request(ctx.app).post('/auth/login').send({ email: 'student1@test.example', password: PASSWORD, redirect_uri: 'https://evil.example/cb' });
    expect(evil.status).toBe(400);
    expect(evil.body.error.code).toBe('invalid_redirect_uri');
    expect(evil.body.token).toBeUndefined();
  });

  it('refuses login for an inactive student', async () => {
    const res = await request(ctx.app).post('/auth/login').send({ email: 'inactive@test.example', password: PASSWORD });
    expect(res.status).toBe(403);
    expect(res.body.error.code).toBe('account_inactive');
  });

  it('validates the request body', async () => {
    const res = await request(ctx.app).post('/auth/login').send({ email: 'not-an-email' });
    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('validation_error');
  });
});

describe('token verification on the SIS API', () => {
  it('returns the caller profile from /auth/me', async () => {
    const res = await request(ctx.app).get('/auth/me').set(bearer(tokenFor(ctx, fx.director)));
    expect(res.status).toBe(200);
    expect(res.body.user.role).toBe('director');
    expect(res.body.profile.name).toBe('Dana Director');
    expect(res.body.university.logo_url).toBe('https://cdn.example/test-logo.png');
  });

  it('rejects an expired token', async () => {
    const expired = tokenFor(ctx, fx.director, { expiresInSeconds: -10 });
    const res = await request(ctx.app).get('/auth/me').set(bearer(expired));
    expect(res.status).toBe(401);
  });

  it('rejects an HS256 token forged with the public key as the secret (algorithm confusion)', async () => {
    const forged = jwt.sign(
      { user_id: fx.director.id, role: 'director', university_id: fx.university.id },
      ctx.keys.publicKey,
      { algorithm: 'HS256', issuer: 'mrsad-mock-sis', audience: ['mock-sis', 'mrsad'], subject: fx.director.id },
    );
    const res = await request(ctx.app).get('/auth/me').set(bearer(forged));
    expect(res.status).toBe(401);
  });

  it('rejects a token with the wrong issuer', async () => {
    const wrongIssuer = jwt.sign(
      { user_id: fx.director.id, role: 'director', university_id: fx.university.id },
      ctx.keys.privateKey,
      { algorithm: 'RS256', issuer: 'someone-else', audience: ['mock-sis', 'mrsad'] },
    );
    const res = await request(ctx.app).get('/auth/me').set(bearer(wrongIssuer));
    expect(res.status).toBe(401);
  });

  it('requires authentication', async () => {
    const res = await request(ctx.app).get('/auth/me');
    expect(res.status).toBe(401);
  });
});
