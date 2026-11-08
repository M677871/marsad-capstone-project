// Phase 10 security review, checked against the running services rather than inside one of them
// (the unit-level half is marsad/backend/tests/test_security.py and the SIS's security.test.js).
//
// It writes nothing to either database. The one thing it changes is in memory: the admin sign-in
// limiter's count for an email address that does not exist, which expires on its own.
import { expect, test } from '@playwright/test';

import { env } from './env.js';
import { bearer, signInOnForm, sisLogin } from './support.js';

const FOREIGN = 'https://evil.example';
const mrsadUi = new URL(env.baseUrl).origin;
const sisUi = new URL(env.sisUi).origin;

const b64url = (value) => Buffer.from(JSON.stringify(value)).toString('base64url');

test.describe('the running stack', () => {
  test('both UIs refuse to be framed and never leak their URL through a Referer', async ({
    request,
  }) => {
    for (const url of [
      `${env.baseUrl}/`,
      `${env.baseUrl}/auth/callback`,
      `${env.baseUrl}/admin/login`,
      `${env.sisLoginUrl}?redirect_uri=x&state=y`,
    ]) {
      const response = await request.get(url);
      expect(response.status(), url).toBe(200);
      const headers = response.headers();
      expect(headers['x-frame-options'], url).toBe('DENY');
      expect(headers['content-security-policy'], url).toContain("frame-ancestors 'none'");
      expect(headers['referrer-policy'], url).toBe('no-referrer');
    }
  });

  test('a browser really does refuse to frame the SIS login page', async ({ page }) => {
    await page.goto('/');
    await page.evaluate((src) => {
      const frame = document.createElement('iframe');
      frame.src = src;
      document.body.append(frame);
    }, env.sisLoginUrl);
    await expect
      .poll(() => page.frames().find((frame) => frame !== page.mainFrame())?.url() ?? '')
      .toMatch(/^chrome-error:/);
  });

  test('a forged sign-in callback is refused and leaves no session behind', async ({ page }) => {
    // Since 2026-11-07 the old callback address only leads back to the sign-in form.
    await page.goto('/auth/callback#token=forged.token.value&state=not-this-browsers');
    await expect(page.getByRole('form', { name: 'Sign in' })).toBeVisible();
    expect(page.url()).not.toContain('forged');
    expect(await page.evaluate(() => sessionStorage.getItem('mrsad.session'))).toBeNull();
  });

  test('a wrong password and an unknown account get the same answer, and nothing is kept', async ({
    page,
  }) => {
    test.skip(!env.password, 'Set E2E_PASSWORD to the SIS SEED_PASSWORD');
    const answers = [];
    for (const identifier of [env.directorEmail, 'nobody-at-all@demo-university.example']) {
      await page.goto('/');
      await signInOnForm(page, identifier, `${env.password}-wrong`);
      const alert = page.getByRole('alert');
      await expect(alert).toBeVisible();
      answers.push(await alert.innerText());
      await expect(page.getByLabel('Password')).toHaveValue('');
      expect(page.url().startsWith(env.baseUrl)).toBe(true);
      expect(await page.evaluate(() => sessionStorage.getItem('mrsad.session'))).toBeNull();
    }
    expect(answers[0]).toBe(answers[1]);
  });

  test('the API takes only tokens the SIS signed, and keeps the two kinds apart', async ({
    request,
  }) => {
    test.skip(!env.password, 'Set E2E_PASSWORD to the SIS SEED_PASSWORD');
    test.skip(!env.adminEmail || !env.adminPassword, 'Set E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD');
    const director = await sisLogin(request, env.directorEmail);
    const claims = JSON.parse(Buffer.from(director.token.split('.')[1], 'base64url').toString());

    // The same claims, unsigned: refused.
    const unsigned = `${b64url({ alg: 'none', typ: 'JWT' })}.${b64url(claims)}.`;
    expect((await request.get(`${env.mrsadApi}/api/me`, { headers: bearer(unsigned) })).status()).toBe(
      401,
    );
    // A real SIS token opens university data but never the admin console...
    expect(
      (await request.get(`${env.mrsadApi}/api/me`, { headers: bearer(director.token) })).status(),
    ).toBe(200);
    expect(
      (
        await request.get(`${env.mrsadApi}/api/admin/universities`, {
          headers: bearer(director.token),
        })
      ).status(),
    ).toBe(401);
    // ...and a Platform Admin token opens the console but never university data.
    const admin = await (
      await request.post(`${env.mrsadApi}/api/admin/auth/login`, {
        data: { email: env.adminEmail, password: env.adminPassword },
      })
    ).json();
    expect(
      (await request.get(`${env.mrsadApi}/api/me`, { headers: bearer(admin.access_token) })).status(),
    ).toBe(401);
  });

  test('CORS: each API answers its own UI and nobody else', async ({ request }) => {
    const allowedOrigin = async (url, origin) => {
      const response = await request.fetch(url, {
        method: 'OPTIONS',
        headers: {
          Origin: origin,
          'Access-Control-Request-Method': 'GET',
          'Access-Control-Request-Headers': 'authorization',
        },
      });
      return response.headers()['access-control-allow-origin'];
    };

    const mrsad = `${env.mrsadApi}/api/me`;
    expect(await allowedOrigin(mrsad, mrsadUi)).toBe(mrsadUi);
    expect(await allowedOrigin(mrsad, sisUi)).toBeUndefined();
    expect(await allowedOrigin(mrsad, FOREIGN)).toBeUndefined();

    // Mrsad's browser code never calls the SIS API (the logo is an <img>), so it is not listed.
    const sis = `${env.sisApi}/auth/me`;
    expect(await allowedOrigin(sis, sisUi)).toBe(sisUi);
    expect(await allowedOrigin(sis, mrsadUi)).toBeUndefined();
    expect(await allowedOrigin(sis, FOREIGN)).toBeUndefined();
  });

  test('a page on another origin cannot open the event socket', async ({ page }) => {
    const socket = `${env.mrsadApi.replace(/^http/, 'ws')}/ws/events`;
    const tryOpen = () =>
      page.evaluate(
        (url) =>
          new Promise((resolve) => {
            const ws = new WebSocket(url);
            ws.onopen = () => {
              ws.close();
              resolve('open');
            };
            ws.onclose = (event) => resolve(`closed ${event.code}`);
          }),
        socket,
      );

    await page.goto(env.sisUi); // a real page, on an origin Mrsad does not serve
    expect(await tryOpen()).toMatch(/^closed/);
    await page.goto('/');
    expect(await tryOpen()).toBe('open'); // and then must authenticate in its first message
  });

  test('both APIs send their security headers', async ({ request }) => {
    const mrsad = (await request.get(`${env.mrsadApi}/api/health`)).headers();
    expect(mrsad['x-content-type-options']).toBe('nosniff');
    expect(mrsad['cache-control']).toBe('no-store');
    expect(mrsad['x-frame-options']).toBe('DENY');

    const sis = (await request.get(`${env.sisApi}/auth/public-key`)).headers();
    expect(sis['x-content-type-options']).toBe('nosniff');
    expect(sis['x-powered-by']).toBeUndefined();
  });

  test('admin sign-in is capped, and says so', async ({ request }) => {
    const email = `nobody-${Date.now()}@example.org`; // its own count: the real admin is untouched
    const codes = [];
    for (let attempt = 0; attempt < 20 && !codes.includes(429); attempt += 1) {
      const response = await request.post(`${env.mrsadApi}/api/admin/auth/login`, {
        data: { email, password: 'not-the-password' },
      });
      codes.push(response.status());
      if (response.status() === 429) {
        expect(Number(response.headers()['retry-after'])).toBeGreaterThan(0);
      }
    }
    expect(codes.at(-1), `statuses: ${codes}`).toBe(429);
    expect(codes.slice(0, -1).every((code) => code === 401)).toBe(true);
  });
});
