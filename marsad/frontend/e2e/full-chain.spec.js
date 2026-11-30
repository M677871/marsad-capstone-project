import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';

import { expect, test } from '@playwright/test';

import { env, fakeCamera, localDate, localTime } from './env.js';
import {
  bearer,
  expectMail,
  mailbox,
  nav,
  openMenuPage,
  signInOnForm,
  signInWithSis,
  sisLogin,
} from './support.js';

test.use({ launchOptions: { args: fakeCamera(env.cameraY4m) }, permissions: ['camera'] });

const chain = {};

const videosBuilt = [env.enrollY4m, env.cameraY4m].every((path) => path && existsSync(path));

test.describe.serial('the full chain: login → attendance → exam → automation → report', () => {
  test.describe.configure({ timeout: 240_000 });
  test.skip(!env.password, 'Set E2E_PASSWORD to the SIS SEED_PASSWORD');
  test.skip(!env.adminEmail || !env.adminPassword, 'Set E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD');
  test.skip(!env.allowMutations, 'Writes data: set E2E_ALLOW_MUTATIONS=1 (disposable databases)');
  test.skip(!videosBuilt, 'Set E2E_ENROLL_Y4M and E2E_CAMERA_Y4M (build them with e2e/make_y4m.py)');

  test.beforeAll(async ({ playwright }) => {
    const request = await playwright.request.newContext();
    const instructor = await sisLogin(request, env.instructorEmail);
    const director = await sisLogin(request, env.directorEmail);
    chain.universityId = instructor.user.university_id;
    chain.instructorToken = instructor.token;
    chain.directorToken = director.token;
    const asDirector = { headers: bearer(director.token) };
    chain.university = await (
      await request.get(`${env.sisApi}/universities/${chain.universityId}`, asDirector)
    ).json();
    chain.instructorName = (
      await (await request.get(`${env.sisApi}/auth/me`, { headers: bearer(instructor.token) })).json()
    ).profile.name;
    chain.sisStudents = await (
      await request.get(`${env.sisApi}/universities/${chain.universityId}/students`, asDirector)
    ).json();
    await request.dispose();
  });

  test('the Platform Admin onboards the university, and only that', async ({ page, request }) => {
    await page.goto('/');
    await signInOnForm(page, env.adminEmail, env.adminPassword);
    await expect(page.getByRole('img', { name: 'Marsad' })).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link')).toHaveText([
      'Universities',
      'Settings',
    ]);

    const onboard = page.getByRole('form', { name: 'Onboard university' });
    await onboard.getByLabel('SIS university id').fill(chain.universityId);
    await onboard.getByLabel('Timezone (IANA)').fill(env.timezone);
    await onboard.getByRole('button', { name: 'Onboard and sync' }).click();
    const row = page.getByRole('row').filter({ hasText: chain.universityId });
    await expect(row).toContainText(chain.university.name);
    await expect(row).toContainText('active');
    await page.getByRole('button', { name: 'Sign out' }).click();
    await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();

    const sections = await (
      await request.get(`${env.mrsadApi}/api/sections`, { headers: bearer(chain.instructorToken) })
    ).json();
    chain.section = sections.find(
      (section) => sections.filter((other) => other.course.id === section.course.id).length === 1,
    );
    expect(chain.section, 'a course the instructor teaches in one section').toBeTruthy();
    chain.course = chain.section.course;

    const rosterIds = await (
      await request.get(`${env.sisApi}/sections/${chain.section.sis_section_id}/roster`, {
        headers: bearer(chain.directorToken),
      })
    ).json();
    chain.roster = chain.sisStudents.filter((student) => rosterIds.includes(student.id));
    expect(chain.roster.length).toBeGreaterThanOrEqual(4);
    [chain.seen, chain.kept, chain.dropped] = chain.roster;
    chain.absent = chain.roster.filter((student) => student.id !== chain.seen.id);

    const local = await (
      await request.get(`${env.mrsadApi}/api/students`, { headers: bearer(chain.directorToken) })
    ).json();
    chain.seenLocalId = local.students.find(
      (row) => row.student.sis_student_id === chain.seen.id,
    ).student.id;
  });

  test('the director sets the course thresholds', async ({ page }) => {
    await signInWithSis(page, env.directorEmail);
    await openMenuPage(page, 'Absence automation');
    await page.getByRole('combobox', { name: 'Course' }).selectOption(chain.course.id);
    const form = page.getByRole('form', { name: 'Absence automation' });
    await form.getByLabel('Warning threshold').fill('1');
    await form.getByLabel('Drop threshold').fill('2');
    await form.getByLabel('Re-ask interval').fill('1');
    await form.getByRole('button', { name: 'Save' }).click();
    await expect(page.getByRole('status')).toContainText('Saved.');
  });

  test('the director enrolls a student with the camera, and checks it works', async ({
    playwright,
  }) => {
    const browser = await playwright.chromium.launch({
      channel: process.env.PW_CHANNEL || undefined,
      args: fakeCamera(env.enrollY4m),
    });
    try {
      const context = await browser.newContext({ baseURL: env.baseUrl, permissions: ['camera'] });
      const page = await context.newPage();
      await signInWithSis(page, env.directorEmail);
      await openMenuPage(page, 'Face enrollment');
      await page.getByRole('combobox', { name: 'Student' }).selectOption(chain.seenLocalId);

      await page.getByRole('button', { name: 'Start camera' }).click();
      for (let shot = 0; shot < 3; shot += 1) {
        await page.getByRole('button', { name: /^Take photo/ }).click();
        await page.waitForTimeout(350);
      }
      await page.getByRole('button', { name: `Enroll ${chain.seen.name}` }).click();
      await expect(page.getByRole('status').filter({ hasText: 'Enrolled from 3 photos' })).toBeVisible({
        timeout: 60_000,
      });
      await expect(page.getByRole('status')).toContainText('The photos themselves were discarded');

      if (await page.getByRole('button', { name: 'Start camera' }).isVisible()) {
        await page.getByRole('button', { name: 'Start camera' }).click();
      }
      await page.getByRole('button', { name: 'Capture and check' }).click();
      await expect(page.getByRole('status').filter({ hasText: 'Recognised' })).toBeVisible({
        timeout: 60_000,
      });
    } finally {
      await browser.close();
    }
  });

  test('the instructor takes attendance with the camera and finalizes it', async ({
    page,
    request,
  }) => {
    const now = new Date();
    const startsAt = new Date(now.getTime() - 5 * 60_000);
    const endsAt = new Date(now.getTime() + 55 * 60_000);
    test.skip(localDate(startsAt) !== localDate(endsAt), 'Too close to local midnight');

    await signInWithSis(page, env.instructorEmail);
    await expect(
      page.getByRole('heading', {
        name: new RegExp(`Good (morning|afternoon|evening), ${chain.instructorName}\\.`),
      }),
    ).toBeVisible();
    const logo = page.getByAltText(`${chain.university.name} logo`);
    await expect(logo).toBeVisible();
    expect(await logo.getAttribute('src')).toBe(chain.university.logo_url);
    await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link')).toHaveText([
      'Dashboard',
      'Attendance',
      'Proctoring',
      'Reports',
      'Help',
    ]);

    await nav(page, 'Attendance');
    const extra = page.getByRole('form', { name: 'Create extra session' });
    await extra.getByLabel('Course and section').selectOption(chain.section.id);
    await extra.getByLabel('Date').fill(localDate(now));
    await extra.getByLabel('Start').fill(localTime(startsAt));
    await extra.getByLabel('End').fill(localTime(endsAt));
    await extra.getByRole('button', { name: 'Add extra session' }).click();

    const detected = page.locator('.card').filter({ hasText: 'In progress' });
    await expect(detected).toContainText(chain.course.course_code);
    await expect(detected).toContainText('Extra session');
    await nav(page, 'Dashboard');
    await expect(page.locator('.card').filter({ hasText: localTime(startsAt) })).toContainText(
      chain.course.course_code,
    );

    await nav(page, 'Attendance');
    await page.getByRole('button', { name: 'Take attendance' }).click();
    const live = page.getByRole('region', { name: 'Taking attendance' });
    await expect(live).toContainText('Nobody has been recognised yet.');
    await expect(live).toContainText('These become absences only when you finalize the session.');

    const started = Date.now();
    await page.getByRole('button', { name: 'Start camera' }).click();
    const presentRow = live
      .getByRole('table', { name: 'Present' })
      .locator('tr')
      .filter({ hasText: chain.seen.name });
    await expect(presentRow).toBeVisible({ timeout: 90_000 });
    console.log(`attendance: recognised after ${((Date.now() - started) / 1000).toFixed(1)}s`);
    await expect(presentRow).toContainText('AI · unreviewed');
    await presentRow.getByRole('button', { name: 'Confirm' }).click();
    await expect(presentRow).toContainText('AI · confirmed');

    await page.getByRole('button', { name: 'End session' }).click();
    await expect(live).toContainText('Ended — not finalized');

    const asInstructor = { headers: bearer(chain.instructorToken) };
    const pending = await (
      await request.get(`${env.mrsadApi}/api/attendance/pending-finalization`, asInstructor)
    ).json();
    const mine = pending.find(
      (item) => item.course.id === chain.course.id && item.session_date === localDate(now),
    );
    expect(mine, 'the session should be waiting to be finalized').toBeTruthy();

    await page.getByRole('button', { name: 'Finalize attendance' }).click();
    await expect
      .poll(async () => {
        const after = await (
          await request.get(`${env.mrsadApi}/api/attendance/sessions/${mine.id}`, asInstructor)
        ).json();
        return after.session.status;
      })
      .toBe('finalized');

    const finalized = await (
      await request.get(`${env.mrsadApi}/api/attendance/sessions/${mine.id}`, asInstructor)
    ).json();
    const present = finalized.records.filter((record) => record.status === 'present');
    const absent = finalized.records.filter((record) => record.status === 'absent');
    expect(present.map((record) => record.name)).toEqual([chain.seen.name]);
    expect(present[0].marked_by).toBe('ai');
    expect(present[0].review_status).toBe('confirmed');
    expect(absent.map((record) => record.name).sort()).toEqual(
      chain.absent.map((student) => student.name).sort(),
    );
    expect(absent.every((record) => record.marked_by.startsWith('instructor:'))).toBe(true);
    expect(absent.every((record) => record.confidence === null)).toBe(true);

    // QA B8: a finalized meeting is closed for good. The page leads to its register instead of
    // offering a second one, and the API refuses to start the meeting again.
    const closed = page.locator('.card').filter({ hasText: 'In progress' });
    await expect(closed).toContainText('Attendance finalized');
    await expect(closed.getByRole('button', { name: 'Take attendance' })).toHaveCount(0);
    await expect(closed.getByRole('link', { name: 'View attendance' })).toHaveAttribute(
      'href',
      `/reports/sessions/${mine.id}`,
    );
    const current = await (
      await request.get(`${env.mrsadApi}/api/attendance/current`, asInstructor)
    ).json();
    const again = await request.post(`${env.mrsadApi}/api/attendance/sessions`, {
      ...asInstructor,
      data: { session_key: current.session.key },
    });
    expect(again.status()).toBe(409);
    expect((await again.json()).error.code).toBe('already_finalized');
  });

  test('each absent student, and their instructor, gets the warning letter', async ({
    page,
    request,
  }) => {
    const code = chain.course.course_code;
    for (const student of chain.absent) {
      await expectMail(request, student.email, new RegExp(`^Attendance warning — ${code}$`));
      await expectMail(
        request,
        env.instructorEmail,
        new RegExp(`^Attendance warning — ${student.name}, ${code}$`),
      );
    }
    const mail = await mailbox(request);
    expect(mail.some((message) => message.to.includes(chain.seen.email.toLowerCase()))).toBe(false);

    await signInWithSis(page, env.instructorEmail);
    await openMenuPage(page, 'Notifications');
    await expect(page.getByRole('alert')).toContainText('not set up');
    const attempts = page.getByRole('table', { name: 'Notification attempts' });
    const warnings = attempts.locator('tr').filter({ hasText: 'Absence warning' });
    const channel = (name) => page.getByRole('cell', { name, exact: true });
    const result = (status) => page.locator('.pill').getByText(status, { exact: true });
    const expected = chain.absent.length * 2;
    await expect(warnings.filter({ has: channel('email') }).filter({ has: result('sent') })).toHaveCount(
      expected,
    );
    await expect(
      warnings.filter({ has: channel('whatsapp') }).filter({ has: result('failed') }),
    ).toHaveCount(expected);
  });

  test('an exam: arrivals, a paired room camera, the settled register, the notices', async ({
    page,
    context,
    request,
  }) => {
    await signInWithSis(page, env.instructorEmail);
    await nav(page, 'Proctoring');
    await page
      .getByRole('checkbox', { name: `${chain.course.course_code}-${chain.section.section_name}` })
      .check();
    await page.getByRole('button', { name: 'Start exam' }).click();
    const exam = page.getByRole('region', { name: 'Exam' });
    await expect(exam.locator('.pill').first()).toHaveText('Students arriving');

    await page.getByRole('button', { name: 'Start camera' }).click();
    const register = page.getByRole('table', { name: 'Exam register' });
    await expect(register.locator('tr').filter({ hasText: chain.seen.name })).toContainText(
      /seen \d/,
      { timeout: 90_000 },
    );
    await expect(register).not.toContainText('absent');

    await page.getByLabel('Camera label').fill('Back of hall');
    await page.getByRole('button', { name: 'Get a pairing code' }).click();
    const issued = page.getByRole('status').filter({ hasText: 'This is the only time the code is shown' });
    const code = (await issued.locator('code').textContent()).trim();
    const tablet = await context.newPage();
    await tablet.goto('/camera');
    await tablet.getByLabel('Pairing code').fill(code);
    await tablet.getByRole('button', { name: 'Pair' }).click();
    await expect(tablet.getByText('Paired as')).toContainText('Back of hall');
    await tablet.getByRole('button', { name: 'Start streaming' }).click();
    await expect(tablet.locator('.pill')).toHaveText('streaming');
    for (const student of chain.roster) {
      await expect(tablet.locator('body')).not.toContainText(student.name);
    }

    await page.getByRole('button', { name: 'Settle the register now' }).click();
    await expect(exam.locator('.pill').first()).toHaveText('Monitoring');
    await expect(register.locator('tr').filter({ hasText: chain.seen.name })).toContainText('present');
    for (const student of chain.absent) {
      await expect(register.locator('tr').filter({ hasText: student.name })).toContainText('absent');
    }

    for (const student of chain.absent) {
      await expectMail(request, student.email, new RegExp(`^Exam absence — ${chain.course.course_name}$`));
      await expectMail(
        request,
        env.instructorEmail,
        new RegExp(`^Exam absence — ${student.name}, ${chain.course.course_name}$`),
      );
    }

    await page.getByRole('button', { name: 'End exam' }).click();
    await expect(exam.locator('.pill').first()).toHaveText('Ended');
    await expect(tablet.locator('.pill')).toHaveText('exam ended', { timeout: 30_000 });

    const flagged = page.getByRole('table', { name: 'Proctoring events' });
    if (await flagged.isVisible()) {
      for (const button of await flagged.getByRole('button', { name: 'Dismiss' }).all()) {
        await button.click();
      }
    }
  });

  test('drop decisions arrive grouped by course, in the platform only; No sends a reminder', async ({
    page,
    request,
  }) => {
    await signInWithSis(page, env.instructorEmail);
    const group = page
      .getByRole('region', { name: 'Drop decisions' })
      .getByRole('group', { name: `Drop decisions for ${chain.course.course_code}` });
    await expect(group).toContainText(`${chain.absent.length} students`);
    for (const student of chain.absent) {
      await expect(group).toContainText(
        `${student.name} has reached 2 absences in ${chain.course.course_name}.`,
      );
    }

    await group.getByRole('button', { name: `No, keep ${chain.kept.name}` }).click();
    await expect(group.getByRole('button', { name: `No, keep ${chain.kept.name}` })).toHaveCount(0);
    await expectMail(request, chain.kept.email, /^Attendance reminder$/);
  });

  test('Yes drops the student in the SIS first, then in Marsad', async ({ page, request }) => {
    test.skip(!env.allowSisMutations, 'Writes to the SIS: set E2E_ALLOW_SIS_MUTATIONS=1');
    await signInWithSis(page, env.instructorEmail);
    const group = page
      .getByRole('region', { name: 'Drop decisions' })
      .getByRole('group', { name: `Drop decisions for ${chain.course.course_code}` });

    const decision = page.waitForResponse(
      (response) => response.url().endsWith('/decision') && response.request().method() === 'POST',
    );
    await group.getByRole('button', { name: `Yes, drop ${chain.dropped.name}` }).click();
    await page.getByRole('dialog', { name: 'Drop Student' }).getByRole('button', { name: 'Yes, Drop Student' }).click();
    const answer = await decision;
    expect(answer.status()).toBe(200);
    expect((await answer.json()).dropped).toBe(true);
    await expect(group.getByRole('button', { name: `Yes, drop ${chain.dropped.name}` })).toHaveCount(0);

    const rosterIds = await (
      await request.get(`${env.sisApi}/sections/${chain.section.sis_section_id}/roster`, {
        headers: bearer(chain.directorToken),
      })
    ).json();
    expect(rosterIds).not.toContain(chain.dropped.id);
    expect(rosterIds).toContain(chain.kept.id);
    await expect(group).toContainText(`${chain.absent.length - 2} student`);
  });

  test('the reports show the chain — and are only ever pulled, never sent', async ({
    page,
    request,
  }) => {
    await signInWithSis(page, env.instructorEmail);
    await nav(page, 'Reports');
    await page.getByRole('combobox', { name: 'Course' }).selectOption(chain.course.id);

    // Since 2026-11-28 the absences open as a chart; the table view lists the same numbers, with
    // the student's name as each row's header (so Absences is the row's second cell).
    await page
      .getByRole('group', { name: 'Show absences as' })
      .getByRole('button', { name: 'Table' })
      .click();
    const summary = page.getByRole('table', { name: 'Absences this semester' });
    const keptRow = summary.locator('tr').filter({ hasText: chain.kept.name });
    await expect(keptRow.getByRole('rowheader')).toHaveText(chain.kept.name);
    await expect(keptRow.getByRole('cell').nth(1)).toHaveText('2');
    await expect(keptRow).toContainText('of 2');
    await expect(summary).not.toContainText(chain.seen.name);

    await page.getByLabel('Date').fill(localDate(new Date()));
    await expect(page.getByRole('table', { name: 'Absent that day' })).toContainText(chain.kept.name);

    await page.getByRole('tab', { name: 'Exams' }).click();
    await page.getByRole('table', { name: 'Past exams' }).getByRole('button', { name: 'Open report' }).first().click();
    await expect(page.getByRole('table', { name: 'Present at the exam' })).toContainText(chain.seen.name);
    await expect(page.getByRole('table', { name: 'Absent from the exam' })).toContainText(chain.kept.name);

    const subjects = (await mailbox(request)).map((mail) => mail.subject);
    expect(subjects.length).toBeGreaterThan(0);
    for (const subject of subjects) {
      expect(subject).toMatch(/^(Attendance warning|Attendance reminder|Exam absence)\b/);
    }
  });

  test('the report workspace: the matrix, one student’s record, an exam table, an export', async ({
    page,
  }) => {
    const escaped = (name) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const named = (name) => new RegExp(`^${escaped(name)}, `);
    await signInWithSis(page, env.instructorEmail);
    await nav(page, 'Reports');
    await page.getByRole('combobox', { name: 'Course' }).selectOption(chain.course.id);
    // Since 2026-11-28 the summary tile counts them ("N at the drop threshold"); the "At or above
    // drop" label moved to the standing chart below it.
    await expect(page.getByRole('region', { name: 'Summary' })).toContainText('at the drop threshold');

    await page.getByRole('tab', { name: 'Attendance Matrix' }).click();
    const matrix = page.getByRole('table', { name: 'Attendance matrix' });
    const seenCell = matrix.getByRole('button', { name: named(chain.seen.name) }).first();
    await expect(seenCell).toHaveAccessibleName(/: Present$/);
    await seenCell.hover();
    await expect(page.getByRole('tooltip')).toContainText('Marked by AI');
    await expect(page.getByRole('tooltip')).toContainText('Confidence');
    const keptCell = matrix.getByRole('button', { name: named(chain.kept.name) }).first();
    await expect(keptCell).toHaveAccessibleName(/: Absent$/);
    await keptCell.focus();
    await expect(page.getByRole('tooltip')).toContainText('Marked by Instructor');

    await page.getByRole('tab', { name: 'Students' }).click();
    await page.getByRole('table', { name: 'Students' }).getByRole('button', { name: chain.kept.name }).click();
    const drawer = page.getByRole('dialog', { name: new RegExp(chain.kept.name) });
    await expect(drawer.getByRole('table', { name: 'Attendance timeline' })).toContainText('Absent');
    await expect(drawer.getByRole('table', { name: 'Drop decisions' })).toContainText('Kept (No)');
    const notices = drawer.getByRole('table', { name: 'Notices' });
    await expect(notices).toContainText('absence warning');
    await expect(notices).toContainText('sent');
    await expect(notices).toContainText('failed');
    await page.keyboard.press('Escape');
    await expect(drawer).toHaveCount(0);

    await page.getByRole('tab', { name: 'Exams' }).click();
    await page.getByRole('table', { name: 'Past exams' }).getByRole('button', { name: 'Open report' }).first().click();
    await page.getByRole('button', { name: 'All students' }).click();
    const register = page.getByRole('table', { name: 'Exam register' });
    await expect(register.getByRole('row', { name: new RegExp(chain.seen.name) })).toContainText('present');
    await page.getByRole('group', { name: 'Group' }).getByRole('button', { name: 'Absent' }).click();
    await expect(register).toContainText(chain.kept.name);
    await expect(register).not.toContainText(chain.seen.name);

    await page.getByRole('button', { name: 'Back to Reports' }).click();
    await page.getByRole('tab', { name: 'Students' }).click();
    await page.getByRole('searchbox', { name: 'Search students' }).fill(chain.kept.name);
    await expect(page.getByRole('table', { name: 'Students' })).not.toContainText(chain.seen.name);
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export CSV' }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(/^marsad-students-.+.csv$/);
    const csv = await readFile(await file.path(), 'utf8');
    expect(csv).toContain('Absences (official)');
    expect(csv).toContain(chain.kept.name);
    expect(csv).not.toContain(chain.seen.name);
  });

  test('a student sees their own record, and nobody else’s', async ({ page }) => {
    await signInWithSis(page, chain.kept.email);
    await expect(page.getByRole('region', { name: 'Drop decisions' })).toHaveCount(0);

    await nav(page, 'Reports');
    await expect(page.getByRole('heading', { name: 'My attendance' })).toBeVisible();
    const row = page
      .getByRole('table', { name: 'My courses' })
      .locator('tr')
      .filter({ hasText: chain.course.course_code });
    await expect(row).toContainText('0%');
    await expect(row).toContainText('of 2');
    await expect(page.getByRole('table', { name: 'My sessions' })).toContainText('absent');
    await expect(page.getByRole('table', { name: 'My exams' })).toContainText('absent');
    for (const other of chain.roster.filter((student) => student.id !== chain.kept.id)) {
      await expect(page.locator('body')).not.toContainText(other.name);
    }

    await nav(page, 'Help');
    await expect(page.getByText('Help for students.')).toBeVisible();
  });
});
