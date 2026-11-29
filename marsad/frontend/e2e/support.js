import { expect } from '@playwright/test';

import { env } from './env.js';

export async function sisLogin(request, email) {
  const response = await request.post(`${env.sisApi}/auth/login`, {
    data: { email, password: env.password },
  });
  expect(response.status(), `SIS login for ${email}`).toBe(200);
  return response.json();
}

export const bearer = (token) => ({ Authorization: `Bearer ${token}` });

export async function signInWithSis(page, email) {
  await page.goto('/');
  await signInOnForm(page, email, env.password);
  await page.waitForURL('**/dashboard');
  expect(page.url().startsWith(env.baseUrl)).toBe(true);
  expect(page.url()).not.toContain('token');
}

export async function signInOnForm(page, identifier, password) {
  await page.getByLabel('Username or email').fill(identifier);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Login' }).click();
}

export const nav = (page, name) =>
  page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name }).click();

export async function openMenuPage(page, name) {
  await page.locator('.user-trigger').click();
  await page.getByRole('link', { name }).click();
}

export async function mailbox(request) {
  const response = await request.get(`${env.mailpit}/api/v1/messages?limit=500`);
  expect(response.status(), 'Mailpit API').toBe(200);
  const { messages } = await response.json();
  return messages.map((message) => ({
    to: message.To.map((recipient) => recipient.Address.toLowerCase()),
    subject: message.Subject,
  }));
}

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
