import { Prisma } from '@prisma/client';
import request from 'supertest';
import { afterAll, afterEach, describe, expect, it, vi } from 'vitest';

import { createApp } from '../src/app.js';
import { loadConfig } from '../src/config.js';
import { SERVICE_KEY, buildContext } from './helpers.js';

const ctx = buildContext();
afterAll(() => ctx.prisma.$disconnect());
afterEach(() => vi.restoreAllMocks());

const CANARY_EMAIL = 'canary-7d1e@example.org';
const CANARY_HASH = '$2b$04$canaryhashcanaryhashcanaryhashcanaryhashcanaryhash';

/** An app whose health check fails with `error`, so it reaches the unhandled-error path. */
function appFailingWith(error) {
  const prisma = { university: { findFirst: () => Promise.reject(error) } };
  return createApp({ config: ctx.config, prisma, keys: ctx.keys });
}

function capturedErrorLog() {
  const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
  return () => spy.mock.calls.map((args) => args.map(String).join(' ')).join('\n');
}

describe('unhandled errors are logged without the data they failed on', () => {
  it('a real Prisma validation error keeps the email and password hash out of the log', async () => {
    // Missing `role`: Prisma rejects it before any query, quoting the whole invocation.
    const error = await ctx.prisma.user
      .create({ data: { email: CANARY_EMAIL, password_hash: CANARY_HASH } })
      .catch((caught) => caught);
    expect(error).toBeInstanceOf(Prisma.PrismaClientValidationError);
    expect(error.message).toContain(CANARY_EMAIL); // what would have been logged before

    const log = capturedErrorLog();
    const res = await request(appFailingWith(error)).get('/health');

    expect(res.status).toBe(500);
    expect(res.body).toEqual({ error: { code: 'internal_error', message: 'Internal server error' } });
    expect(log()).toContain('PrismaClientValidationError (message withheld)');
    expect(log()).toMatch(/\n\s+at /); // the frames that say where are kept
    expect(log()).not.toContain(CANARY_EMAIL);
    expect(log()).not.toContain(CANARY_HASH);
  });

  it('an unmapped known request error logs its code, model and fields but not its message', async () => {
    const error = new Prisma.PrismaClientKnownRequestError(`value too long: ${CANARY_EMAIL}`, {
      code: 'P2000',
      clientVersion: 'test',
      meta: { modelName: 'User', target: ['email'] },
    });
    const log = capturedErrorLog();
    await request(appFailingWith(error)).get('/health').expect(500);

    expect(log()).toContain('PrismaClientKnownRequestError code=P2000 model=User fields=email');
    expect(log()).not.toContain(CANARY_EMAIL);
  });

  it('a programming error keeps its message, which is what fixes it', async () => {
    const log = capturedErrorLog();
    await request(appFailingWith(new TypeError('cannot read properties of undefined'))).get('/health').expect(500);
    expect(log()).toContain('cannot read properties of undefined');
  });
});

describe('CORS', () => {
  it('answers a preflight from an allowlisted origin', async () => {
    const res = await request(ctx.app)
      .options('/students')
      .set('Origin', 'http://localhost:5173')
      .set('Access-Control-Request-Method', 'GET')
      .set('Access-Control-Request-Headers', 'authorization');
    expect(res.status).toBe(204);
    expect(res.headers['access-control-allow-origin']).toBe('http://localhost:5173');
  });

  it('gives any other origin no CORS grant', async () => {
    const res = await request(ctx.app)
      .options('/students')
      .set('Origin', 'https://evil.example')
      .set('Access-Control-Request-Method', 'GET');
    expect(res.headers['access-control-allow-origin']).toBeUndefined();

    const simple = await request(ctx.app).get('/auth/public-key').set('Origin', 'https://evil.example');
    expect(simple.headers['access-control-allow-origin']).toBeUndefined();
  });

  const base = { NODE_ENV: 'test', DATABASE_URL: 'postgresql://unused', SERVICE_KEY };

  it.each(['*', 'http://localhost:5173/', 'http://localhost:5173/admin', 'localhost:5173', 'ftp://x.org'])(
    'refuses %s as an allowlist entry at start-up',
    (entry) => {
      expect(() => loadConfig({ ...base, CORS_ORIGINS: `http://localhost:5173,${entry}` })).toThrow(
        /CORS_ORIGINS\.1: .* is not an exact origin/,
      );
    },
  );

  it('accepts a list of exact origins', () => {
    const config = loadConfig({ ...base, CORS_ORIGINS: 'http://localhost:5173, https://sis.example.edu' });
    expect(config.CORS_ORIGINS).toEqual(['http://localhost:5173', 'https://sis.example.edu']);
  });
});
