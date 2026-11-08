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

/** A university user signs in on the one sign-in page (2026-11-07). The SIS check now happens in
 * Mrsad's backend: the browser never leaves Mrsad, and lands on the dashboard as before. */
export async function signInWithSis(page, email) {
  await page.goto('/');
  await signInOnForm(page, email, env.password);
  await page.waitForURL('**/dashboard');
  expect(page.url().startsWith(env.baseUrl)).toBe(true);
  expect(page.url()).not.toContain('token');
}

/** Fills and sends the one sign-in form. */
export async function signInOnForm(page, identifier, password) {
  await page.getByLabel('Username or email').fill(identifier);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Login' }).click();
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
