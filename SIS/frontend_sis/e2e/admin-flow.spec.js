// Director data entry through the real UI against a real SIS API (Phase 2 exit criteria):
// sign in, create a course, a section, a meeting time, and an enrollment, then confirm through
// the API that the SIS persisted them. CREATES DATA — requires E2E_ALLOW_MUTATIONS=1 and should
// point at a disposable, seeded database.
import { expect, test } from '@playwright/test';

import { env } from './env.js';

test.describe('director console', () => {
  test.skip(!env.password, 'Set E2E_PASSWORD to the SIS SEED_PASSWORD');
  test.skip(!env.allowMutations, 'Creates data: set E2E_ALLOW_MUTATIONS=1 (disposable database)');

  test('creates a course, section, schedule, and enrollment that the SIS persists', async ({
    page,
    request,
  }) => {
    const code = `E2E${Date.now().toString().slice(-6)}`;

    // Sign in to the console
    await page.goto('/login');
    await page.getByLabel('Email').fill(env.directorEmail);
    await page.getByLabel('Password', { exact: true }).fill(env.password);
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page.getByRole('heading', { name: 'University' })).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();

    // Course
    await page.getByRole('link', { name: 'Courses' }).click();
    const courseForm = page.getByRole('form', { name: 'New course' });
    await courseForm.getByLabel('Course code').fill(code);
    await courseForm.getByLabel('Course name').fill('End-to-end Verification');
    await courseForm.getByRole('button', { name: 'Add course' }).click();
    const courseRow = page.getByRole('row').filter({ hasText: code });
    await expect(courseRow).toBeVisible();

    // Section
    await courseRow.getByRole('link', { name: 'Sections' }).click();
    const sectionForm = page.getByRole('form', { name: 'New section' });
    await sectionForm.getByLabel('Semester').selectOption({ label: 'Fall 2026' });
    await sectionForm.getByLabel('Section name').fill('Z');
    await sectionForm.getByLabel('Instructor').selectOption({ label: 'Dr. Hamid El Debs' });
    await sectionForm.getByLabel('Room').fill('E2E Lab');
    await sectionForm.getByRole('button', { name: 'Add section' }).click();
    const detail = page.getByRole('region', { name: `Section ${code}-Z` });
    await expect(detail).toBeVisible();

    // Weekly schedule
    const slotForm = detail.getByRole('form', { name: 'Add meeting time' });
    await slotForm.getByLabel('Day').selectOption('Wednesday');
    await slotForm.getByLabel('Start').fill('10:00');
    await slotForm.getByLabel('End').fill('11:30');
    await slotForm.getByRole('button', { name: 'Add meeting time' }).click();
    const schedule = detail.getByRole('table', { name: 'Weekly schedule' });
    await expect(schedule).toContainText('Wednesday');
    await expect(schedule).toContainText('11:30');

    // Enrollment
    const enrollForm = detail.getByRole('form', { name: 'Enroll student' });
    await enrollForm.getByLabel('Student').selectOption({ label: 'Sara Nassar (S2026001)' });
    await enrollForm.getByRole('button', { name: 'Enroll' }).click();
    const saraRow = detail.getByRole('table', { name: 'Roster' }).getByRole('row').filter({ hasText: 'Sara Nassar' });
    await expect(saraRow).toContainText('enrolled');

    // Selection lives in the URL: a reload shows the same section.
    await page.reload();
    await expect(page.getByRole('region', { name: `Section ${code}-Z` })).toBeVisible();

    // Confirm through the SIS API that everything was persisted.
    const login = await request.post(`${env.apiUrl}/auth/login`, {
      data: { email: env.directorEmail, password: env.password },
    });
    const { token, user } = await login.json();
    const auth = { headers: { Authorization: `Bearer ${token}` } };
    const get = async (path) => {
      const response = await request.get(`${env.apiUrl}${path}`, auth);
      expect(response.ok(), path).toBe(true);
      return response.json();
    };

    const course = (await get(`/universities/${user.university_id}/courses`)).find(
      (c) => c.course_code === code,
    );
    expect(course).toMatchObject({ course_name: 'End-to-end Verification' });
    const [section] = await get(`/courses/${course.id}/sections`);
    const hamid = (await get(`/universities/${user.university_id}/instructors`)).find(
      (i) => i.name === 'Dr. Hamid El Debs',
    );
    expect(section).toMatchObject({ section_name: 'Z', room: 'E2E Lab', instructor_id: hamid.id });
    expect(await get(`/sections/${section.id}/schedule`)).toEqual([
      expect.objectContaining({ day_of_week: 'Wednesday', start_time: '10:00', end_time: '11:30' }),
    ]);
    const sara = (await get(`/universities/${user.university_id}/students`)).find(
      (s) => s.name === 'Sara Nassar',
    );
    expect(await get(`/sections/${section.id}/roster`)).toEqual([sara.id]);

    // Drop through the UI (with confirmation), then re-enroll.
    const reloaded = page.getByRole('region', { name: `Section ${code}-Z` });
    const row = reloaded.getByRole('table', { name: 'Roster' }).getByRole('row').filter({ hasText: 'Sara Nassar' });
    await row.getByRole('button', { name: 'Drop' }).click();
    const dialog = page.getByRole('dialog', { name: 'Drop Student' });
    await expect(dialog.getByRole('button', { name: 'No, Cancel' })).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(dialog).toBeHidden();
    await expect(row.getByRole('button', { name: 'Drop' })).toBeFocused();
    expect(await get(`/sections/${section.id}/roster`)).toEqual([sara.id]);
    await row.getByRole('button', { name: 'Drop' }).click();
    await dialog.getByRole('button', { name: 'Yes, Drop Student' }).click();
    await expect(row).toContainText('dropped');
    expect(await get(`/sections/${section.id}/roster`)).toEqual([]);
    await row.getByRole('button', { name: 'Re-enroll' }).click();
    await expect(row).toContainText('enrolled');
    expect(await get(`/sections/${section.id}/roster`)).toEqual([sara.id]);
  });
});
