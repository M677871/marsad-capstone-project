// Small helpers shared by the end-to-end specs. They talk to the real services only.
import { expect } from '@playwright/test';

import { env } from './env.js';

/** POST /auth/login on the SIS itself, as a service would. Returns `{ token, user }`. */
export async function sisLogin(request, email) {
  const response = await request.post(`${env.sisApi}/auth/login`, {
    data: { email, password: env.password },
  });
  expect(response.status(), `SIS login for ${email}`).toBe(200);
  return response.json();
}

export const bearer = (token) => ({ Authorization: `Bearer ${token}` });

/** The browser half of §6.2: Mrsad → the SIS's own hosted login page → back to the dashboard. */
export async function signInWithSis(page, email) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Login with SIS' }).click();
  await page.waitForURL((url) => url.href.startsWith(env.sisLoginUrl));
  await expect(page.getByRole('heading', { name: 'Mock SIS — Sign in' })).toBeVisible();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(env.password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.waitForURL('**/dashboard');
  // The token must not linger in the address bar or the history.
  expect(page.url()).not.toContain('token');
}

export const nav = (page, name) =>
  page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name }).click();

/** Opens a page that lives in the user menu rather than the five-item nav. */
export async function openMenuPage(page, name) {
  await page.locator('.user-trigger').click();
  await page.getByRole('link', { name }).click();
}

/** Every message Mailpit has received, as `{ to: [addresses], subject }`. */
export async function mailbox(request) {
  const response = await request.get(`${env.mailpit}/api/v1/messages?limit=500`);
  expect(response.status(), 'Mailpit API').toBe(200);
  const { messages } = await response.json();
  return messages.map((message) => ({
    to: message.To.map((recipient) => recipient.Address.toLowerCase()),
    subject: message.Subject,
  }));
}

/** Waits until Mailpit holds a message to `address` whose subject matches `subject`. */
export async function expectMail(request, address, subject) {
  await expect
    .poll(
      async () =>
        (await mailbox(request)).some(
          (mail) => mail.to.includes(address.toLowerCase()) && subject.test(mail.subject),
        ),
      { message: `an email to ${address} matching ${subject}`, timeout: 30_000 },
    )
    .toBe(true);
}
