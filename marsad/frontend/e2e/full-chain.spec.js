// Phase 10: the whole platform, end to end, across both systems and every real service.
//
//   admin onboards the SIS university → director sets a course's thresholds → director enrolls a
//   student's face with the camera → instructor signs in through the SIS, takes attendance with
//   the camera and finalizes → warning letters → an exam: arrivals, a paired room camera, the
//   settled register, absence notices → drop decisions: No sends a reminder, Yes drops in the SIS
//   first → the reports → a student's own view.
//
// Nothing is mocked. The webcam is replaced by a Y4M file of real LFW photographs, so the path
// from getUserMedia through the /ws/camera socket, MTCNN, the embedder, pgvector, the K-of-T
// confirmation and every write after it is the real one. Enrollment uses the identity's FIRST
// photographs and the classroom camera its LATER ones: the model never matches a face against
// the same picture it was enrolled with.
//
// It writes to both systems, so it refuses to run without E2E_ALLOW_MUTATIONS=1 and — for the
// one SIS write — E2E_ALLOW_SIS_MUTATIONS=1. Point both APIs at disposable databases. The steps
// share state and run in order; a failed step skips the rest. See e2e/env.js and the root README.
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
  signInWithSis,
  sisLogin,
} from './support.js';

test.use({ launchOptions: { args: fakeCamera(env.cameraY4m) }, permissions: ['camera'] });

/** What each step learns and the next one needs. */
const chain = {};

const videosBuilt = [env.enrollY4m, env.cameraY4m].every((path) => path && existsSync(path));

test.describe.serial('the full chain: login → attendance → exam → automation → report', () => {
  test.describe.configure({ timeout: 240_000 });
  test.skip(!env.password, 'Set E2E_PASSWORD to the SIS SEED_PASSWORD');
  test.skip(!env.adminEmail || !env.adminPassword, 'Set E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD');
  test.skip(!env.allowMutations, 'Writes data: set E2E_ALLOW_MUTATIONS=1 (disposable databases)');
  test.skip(!videosBuilt, 'Set E2E_ENROLL_Y4M and E2E_CAMERA_Y4M (build them with e2e/make_y4m.py)');

  // Everything the assertions expect is read from the SIS at run time (D-TEST-2): the names,
  // the rosters and the addresses are the SIS's to change.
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
    await page.getByRole('button', { name: 'Login as Admin' }).click();
    await page.getByLabel('Email').fill(env.adminEmail);
    await page.getByLabel('Password').fill(env.adminPassword);
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page.getByText('Mrsad · Platform administration')).toBeVisible();
    // Different role, different surface: no university navigation at all.
    await expect(page.getByRole('navigation', { name: 'Main' })).toHaveCount(0);

    const onboard = page.getByRole('form', { name: 'Onboard university' });
    await onboard.getByLabel('SIS university id').fill(chain.universityId);
    await onboard.getByLabel('Timezone (IANA)').fill(env.timezone);
    await onboard.getByRole('button', { name: 'Onboard and sync' }).click();
    const row = page.getByRole('row').filter({ hasText: chain.universityId });
    await expect(row).toContainText(chain.university.name); // the name came from the SIS
    await expect(row).toContainText('active');
    await page.getByRole('button', { name: 'Sign out' }).click();
    await expect(page.getByRole('button', { name: 'Login with SIS' })).toBeVisible();

    // The sync brought the SIS's reference data across. Use a course this instructor teaches
    // through exactly one section, so every later count is about one roster.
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
    // One to recognise, one to keep, one to drop, and at least one left undecided.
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
    // Low on purpose: the first absence warns, the second asks about dropping.
    await form.getByLabel('Warning threshold').fill('1');
    await form.getByLabel('Drop threshold').fill('2');
    await form.getByLabel('Re-ask interval').fill('1');
    await form.getByRole('button', { name: 'Save' }).click();
    await expect(page.getByRole('status')).toContainText('Saved.');
  });

  test('the director enrolls a student with the camera, and checks it works', async ({
    playwright,
  }) => {
    // Its own browser: this camera shows the identity's FIRST photographs only.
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
        // The video cycles through the photographs; spacing the shots takes different ones.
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
    // The logo comes live from the SIS through /api/branding — never hardcoded.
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

    // An extra session covering right now makes "what is happening now" deterministic. This is
    // the real §4.11 B feature, not a fixture.
    await nav(page, 'Attendance');
    const extra = page.getByRole('form', { name: 'Create extra session' });
    await extra.getByLabel('Course and section').selectOption(chain.section.id);
    await extra.getByLabel('Date').fill(localDate(now));
    await extra.getByLabel('Start').fill(localTime(startsAt));
    await extra.getByLabel('End').fill(localTime(endsAt));
    await extra.getByRole('button', { name: 'Add extra session' }).click();

    // Detected with no course picker anywhere, and on the dashboard as today's session.
    const detected = page.locator('.card').filter({ hasText: 'In progress' });
    await expect(detected).toContainText(chain.course.course_code);
    await expect(detected).toContainText('extra session');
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
    // Scoped to the Present table: the name is in "Not seen yet" from the first render.
    const presentRow = live
      .getByRole('table', { name: 'Present' })
      .locator('tr')
      .filter({ hasText: chain.seen.name });
    await expect(presentRow).toBeVisible({ timeout: 90_000 });
    console.log(`attendance: recognised after ${((Date.now() - started) / 1000).toFixed(1)}s`);
    await expect(presentRow).toContainText('AI · unreviewed'); // the model's, not yet a person's
    await presentRow.getByRole('button', { name: 'Confirm' }).click();
    await expect(presentRow).toContainText('AI · confirmed');

    await page.getByRole('button', { name: 'End session' }).click();
    await expect(live).toContainText('Ended — not finalized'); // ending decides nothing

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
    expect(present[0].marked_by).toBe('ai'); // still the model's observation, now confirmed
    expect(present[0].review_status).toBe('confirmed');
    // Finalize created the absences, and they are the instructor's, not the model's.
    expect(absent.map((record) => record.name).sort()).toEqual(
      chain.absent.map((student) => student.name).sort(),
    );
    expect(absent.every((record) => record.marked_by.startsWith('instructor:'))).toBe(true);
    expect(absent.every((record) => record.confidence === null)).toBe(true);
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
    // The student the camera recognised is never written to.
    const mail = await mailbox(request);
    expect(mail.some((message) => message.to.includes(chain.seen.email.toLowerCase()))).toBe(false);

    // WhatsApp has no credentials in this stack: every attempt is recorded as failed, with the
    // reason, rather than skipped or reported as sent.
    await signInWithSis(page, env.instructorEmail);
    await openMenuPage(page, 'Notifications');
    await expect(page.getByRole('alert')).toContainText('not set up');
    const attempts = page.getByRole('table', { name: 'Notification attempts' });
    const warnings = attempts.locator('tr').filter({ hasText: 'Absence warning' });
    const channel = (name) => page.getByRole('cell', { name, exact: true });
    const result = (status) => page.locator('.pill').getByText(status, { exact: true });
    // One to each absent student and one to their instructor, on each channel.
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
    await expect(register).not.toContainText('absent'); // nobody is, yet

    // A second camera joins with a pairing code, as a tablet at the back of the hall would.
    await page.getByLabel('Camera label').fill('Back of hall');
    await page.getByRole('button', { name: 'Get a pairing code' }).click();
    const issued = page.getByRole('status').filter({ hasText: 'This is the only time the code is shown' });
    const code = (await issued.locator('code').textContent()).trim();
    const tablet = await context.newPage(); // a new tab: no session of its own
    await tablet.goto('/camera');
    await tablet.getByLabel('Pairing code').fill(code);
    await tablet.getByRole('button', { name: 'Pair' }).click();
    await expect(tablet.getByText('Paired as')).toContainText('Back of hall');
    await tablet.getByRole('button', { name: 'Start streaming' }).click();
    await expect(tablet.locator('.pill')).toHaveText('streaming');
    // The device streams and learns nothing: no roster, no names.
    for (const student of chain.roster) {
      await expect(tablet.locator('body')).not.toContainText(student.name);
    }

    await page.getByRole('button', { name: 'Settle the register now' }).click();
    await expect(exam.locator('.pill').first()).toHaveText('Monitoring');
    await expect(register.locator('tr').filter({ hasText: chain.seen.name })).toContainText('present');
    for (const student of chain.absent) {
      await expect(register.locator('tr').filter({ hasText: student.name })).toContainText('absent');
    }

    // Exam-absence notices: each absent student, and the instructor of their own section.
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

    // Whatever the room cameras flagged is the instructor's to review, even after the end.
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

  test('Yes drops the student in the SIS first, then in Mrsad', async ({ page, request }) => {
    test.skip(!env.allowSisMutations, 'Writes to the SIS: set E2E_ALLOW_SIS_MUTATIONS=1');
    await signInWithSis(page, env.instructorEmail);
    const group = page
      .getByRole('region', { name: 'Drop decisions' })
      .getByRole('group', { name: `Drop decisions for ${chain.course.course_code}` });

    const decision = page.waitForResponse(
      (response) => response.url().endsWith('/decision') && response.request().method() === 'POST',
    );
    await group.getByRole('button', { name: `Yes, drop ${chain.dropped.name}` }).click();
    const answer = await decision;
    expect(answer.status()).toBe(200);
    expect((await answer.json()).dropped).toBe(true);
    await expect(group.getByRole('button', { name: `Yes, drop ${chain.dropped.name}` })).toHaveCount(0);

    // The SIS, the system of record, no longer has them on the roster.
    const rosterIds = await (
      await request.get(`${env.sisApi}/sections/${chain.section.sis_section_id}/roster`, {
        headers: bearer(chain.directorToken),
      })
    ).json();
    expect(rosterIds).not.toContain(chain.dropped.id);
    expect(rosterIds).toContain(chain.kept.id);
    // Everyone not yet decided is still waiting, one decision each.
    await expect(group).toContainText(`${chain.absent.length - 2} student`);
  });

  test('the reports show the chain — and are only ever pulled, never sent', async ({
    page,
    request,
  }) => {
    await signInWithSis(page, env.instructorEmail);
    await nav(page, 'Reports');
    await page.getByRole('combobox', { name: 'Course' }).selectOption(chain.course.id);

    const summary = page.getByRole('table', { name: 'Absences this semester' });
    const keptRow = summary.locator('tr').filter({ hasText: chain.kept.name });
    await expect(keptRow.getByRole('cell').nth(2)).toHaveText('2'); // the session and the exam
    await expect(keptRow).toContainText('of 2');
    await expect(summary).not.toContainText(chain.seen.name); // never absent

    await page.getByLabel('Date').fill(localDate(new Date()));
    await expect(page.getByRole('table', { name: 'Absent that day' })).toContainText(chain.kept.name);

    await page.getByRole('tab', { name: 'Exams' }).click();
    await page.getByRole('table', { name: 'Past exams' }).getByRole('button', { name: 'Open report' }).first().click();
    await expect(page.getByRole('table', { name: 'Present at the exam' })).toContainText(chain.seen.name);
    await expect(page.getByRole('table', { name: 'Absent from the exam' })).toContainText(chain.kept.name);

    // Only the three pushed kinds of message ever left the platform: no report, and no drop
    // decision (those live in the platform only).
    const subjects = (await mailbox(request)).map((mail) => mail.subject);
    expect(subjects.length).toBeGreaterThan(0);
    for (const subject of subjects) {
      expect(subject).toMatch(/^(Attendance warning|Attendance reminder|Exam absence)\b/);
    }
  });

  test('the report workspace: the matrix, one student’s record, an exam table, an export', async ({
    page,
  }) => {
    // A matrix cell's accessible name starts "<student name>, <date>: …".
    const escaped = (name) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const named = (name) => new RegExp(`^${escaped(name)}, `);
    await signInWithSis(page, env.instructorEmail);
    await nav(page, 'Reports');
    await page.getByRole('combobox', { name: 'Course' }).selectOption(chain.course.id);
    await expect(page.getByRole('region', { name: 'Summary' })).toContainText('At or above drop');

    // The matrix: the recognised student is present by the AI's mark; the kept one is absent,
    // recorded by Finalize. Each cell explains itself on hover or focus.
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

    // Drill into the kept student from the Students tab: the whole §4.6 history is there.
    await page.getByRole('tab', { name: 'Students' }).click();
    await page.getByRole('table', { name: 'Students' }).getByRole('button', { name: chain.kept.name }).click();
    const drawer = page.getByRole('dialog', { name: new RegExp(chain.kept.name) });
    await expect(drawer.getByRole('table', { name: 'Attendance timeline' })).toContainText('Absent');
    await expect(drawer.getByRole('table', { name: 'Drop decisions' })).toContainText('Kept (No)');
    const notices = drawer.getByRole('table', { name: 'Notices' });
    await expect(notices).toContainText('absence warning');
    await expect(notices).toContainText('sent'); // the email, through Mailpit
    await expect(notices).toContainText('failed'); // WhatsApp, with no Twilio credentials
    await page.keyboard.press('Escape');
    await expect(drawer).toHaveCount(0);

    // The post-exam report as one table, filtered to the absent.
    await page.getByRole('tab', { name: 'Exams' }).click();
    await page.getByRole('table', { name: 'Past exams' }).getByRole('button', { name: 'Open report' }).first().click();
    await page.getByRole('button', { name: 'All students' }).click();
    const register = page.getByRole('table', { name: 'Exam register' });
    await expect(register.getByRole('row', { name: new RegExp(chain.seen.name) })).toContainText('present');
    await page.getByRole('group', { name: 'Group' }).getByRole('button', { name: 'Absent' }).click();
    await expect(register).toContainText(chain.kept.name);
    await expect(register).not.toContainText(chain.seen.name);

    // An export is the filtered view as a file, fetched through the same server checks.
    await page.getByRole('tab', { name: 'Students' }).click();
    await page.getByRole('searchbox', { name: 'Search students' }).fill(chain.kept.name);
    await expect(page.getByRole('table', { name: 'Students' })).not.toContainText(chain.seen.name);
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export CSV' }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(/^mrsad-students-.+.csv$/);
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
