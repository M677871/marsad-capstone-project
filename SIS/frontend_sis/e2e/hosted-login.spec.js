// The hosted "Login with SIS" page (IMPLEMENTATION_PLAN.md §6.2), driven in a real browser
// against a real SIS API. Read-only: it only signs in, so it is safe against a dev database.
import { expect, test } from '@playwright/test';

import { env } from './env.js';
import { verifyRs256 } from './jwt.js';

const loginPath = (params) => `/login?${new URLSearchParams(params).toString()}`;

test.describe('hosted "Login with SIS"', () => {
  test.skip(!env.password, 'Set E2E_PASSWORD to the SIS SEED_PASSWORD');

  test('lands on the allowlisted redirect_uri with a verifiable token and the same state', async ({
    page,
    request,
  }) => {
    const callback = new URL(env.redirectUri);
    const requestedUrls = [];
    // Stand in for the relying party's callback page (Marsad's UI is built in Phase 4).
    await page.route(`${callback.origin}/**`, (route) => {
      requestedUrls.push(route.request().url());
      return route.fulfill({
        contentType: 'text/html',
        body: '<!doctype html><title>Callback</title><p>callback reached</p>',
      });
    });

    const state = `e2e-${Date.now()}-ä&=/`;
    await page.goto(loginPath({ redirect_uri: env.redirectUri, state }));
    await expect(page.getByText(callback.origin)).toBeVisible();

    await page.getByLabel('Email').fill(env.studentEmail);
    const password = page.getByLabel('Password', { exact: true });
    await expect(password).toHaveAttribute('type', 'password');
    await password.fill(env.password);
    await page.keyboard.press('Tab');
    await expect(page.getByRole('button', { name: 'Show password' })).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(password).toHaveAttribute('type', 'text');
    await expect(password).toHaveValue(env.password);
    await page.getByRole('button', { name: 'Hide password' }).click();
    await expect(password).toHaveAttribute('type', 'password');
    await expect(page.getByText(callback.origin)).toBeVisible();
    await page.getByRole('button', { name: 'Sign in' }).click();

    await page.waitForURL((url) => url.href.startsWith(`${env.redirectUri}#`));
    await expect(page.getByText('callback reached')).toBeVisible();

    const landed = new URL(page.url());
    expect(`${landed.origin}${landed.pathname}${landed.search}`).toBe(env.redirectUri);
    // The fragment never reaches a server: the callback request carried no token.
    expect(requestedUrls).toEqual([env.redirectUri]);

    const fragment = new URLSearchParams(landed.hash.slice(1));
    expect(fragment.get('state')).toBe(state);
    const { publicKey } = await (await request.get(`${env.apiUrl}/auth/public-key`)).json();
    const claims = verifyRs256(fragment.get('token'), publicKey);
    expect(claims).toMatchObject({ role: 'student', iss: 'mrsad-mock-sis' });
    expect(claims.aud).toContain('mrsad');
    expect(claims.exp * 1000).toBeGreaterThan(Date.now());
    expect(page.url()).not.toContain(encodeURIComponent(env.password));

    // `location.replace` was used: going back does not return to the filled-in login page.
    await page.goBack().catch(() => null);
    expect(page.url()).not.toContain('/login?');
  });

  test('refuses a redirect_uri that is not on the SIS allowlist', async ({ page }) => {
    const evilHits = [];
    await page.route('https://evil.example/**', (route) => {
      evilHits.push(route.request().url());
      return route.abort();
    });

    await page.goto(loginPath({ redirect_uri: 'https://evil.example/steal', state: 'x' }));
    await page.getByLabel('Email').fill(env.studentEmail);
    await page.getByLabel('Password', { exact: true }).fill(env.password);
    await page.getByRole('button', { name: 'Sign in' }).click();

    await expect(page.getByRole('alert')).toContainText('not on the allowlist');
    expect(new URL(page.url()).pathname).toBe('/login');
    expect(evilHits).toEqual([]);
  });

  test('rejects wrong credentials without leaving the page', async ({ page }) => {
    await page.goto(loginPath({ redirect_uri: env.redirectUri, state: 's' }));
    await page.getByLabel('Email').fill(env.studentEmail);
    await page.getByLabel('Password', { exact: true }).fill('definitely-wrong-password');
    await page.getByRole('button', { name: 'Sign in' }).click();

    await expect(page.getByRole('alert')).toContainText('Invalid email or password');
    expect(new URL(page.url()).pathname).toBe('/login');
  });

  test('refuses a sign-in link without state and never shows the password field', async ({ page }) => {
    await page.goto(loginPath({ redirect_uri: env.redirectUri }));
    await expect(page.getByRole('alert')).toContainText('missing its state value');
    await expect(page.getByLabel('Password', { exact: true })).toHaveCount(0);
  });

  test('the login page refuses to be framed', async ({ request }) => {
    const response = await request.get('/login');
    expect(response.headers()['x-frame-options']).toBe('DENY');
    expect(response.headers()['content-security-policy']).toContain("frame-ancestors 'none'");
  });
});
