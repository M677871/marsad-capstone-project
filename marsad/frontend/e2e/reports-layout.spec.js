import { expect, test } from '@playwright/test';
import { longName, longNumber, routeReports } from './reports-fixtures.js';

const widths = [320, 375, 390, 480, 768, 1024, 1280, 1366, 1440, 1920, 2560];
const reports = '/reports?semester=fall&course=cs';

async function checkLayout(page) {
  const geometry = await page.evaluate(() => {
    const viewport = document.documentElement;
    const surface = document.querySelector('dialog[open]') ?? document.querySelector('main');
    const surfaceBounds = surface.getBoundingClientRect();
    const tables = [...surface.querySelectorAll('.dt-scroll')];
    return {
      // Never below 0: a page narrower than the window (as with a reserved scrollbar) is not an
      // overflow.
      pageOverflow: Math.max(0, viewport.scrollWidth - viewport.clientWidth),
      surfaceOverflow: surface.scrollWidth - surface.clientWidth,
      tableRegionsOutsideSurface: tables.filter((region) => {
        const bounds = region.getBoundingClientRect();
        return bounds.left < surfaceBounds.left - 1 || bounds.right > surfaceBounds.right + 1;
      }).map((region) => region.getAttribute('aria-label')),
      wrappedSingleLineElements: [...surface.querySelectorAll('.dt-table thead th, .pill, .dt-indicator, .badge-draft')]
        .filter((element) => getComputedStyle(element).whiteSpace !== 'nowrap' || element.scrollWidth > element.clientWidth + 1)
        .map((element) => element.textContent),
      // Every badge is a full pill whose marker never shrinks: a dot badge's dot, or (since the
      // 2026-11-28 severity system) an icon badge's icon, which has no dot.
      inconsistentPills: [...surface.querySelectorAll('.pill')].filter((pill) => {
        if (getComputedStyle(pill).borderRadius !== '999px') return true;
        if (pill.classList.contains('has-icon')) {
          const icon = pill.querySelector('svg');
          return !icon || getComputedStyle(icon).flexShrink !== '0';
        }
        return getComputedStyle(pill, '::before').flexShrink !== '0';
      }).map((pill) => pill.textContent),
    };
  });
  expect(geometry).toEqual({
    pageOverflow: 0, surfaceOverflow: 0, tableRegionsOutsideSurface: [], wrappedSingleLineElements: [], inconsistentPills: [],
  });
}

const tab = (page, name) => page.getByRole('tab', { name, exact: true });
const table = (page, name) => page.getByRole('table', { name, exact: true });

async function checkWidths(page, name, capture) {
  for (const width of widths) {
    await test.step(`${name} at ${width}px`, async () => {
      await page.setViewportSize({ width, height: 900 });
      await checkLayout(page);
      if (capture && [320, 1440].includes(width)) await capture(width);
    });
  }
}

for (const role of ['instructor', 'director']) {
  for (const theme of ['light', 'dark']) {
    test(`${role} Reports across viewports in ${theme} mode`, async ({ page }, testInfo) => {
      const { errors } = await routeReports(page, role, theme);
      await page.setViewportSize({ width: widths[0], height: 900 });
      await page.goto(reports);
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      await page.evaluate(() => document.fonts.ready);

      await expect(page.getByRole('figure', { name: 'Students by absence standing' })).toBeVisible();
      await expect(page.getByRole('group', { name: /Absences per student/ })).toBeVisible();
      await expect(table(page, 'Absent that day')).toBeVisible();
      await checkWidths(page, 'Overview charts');
      await page.getByRole('button', { name: 'Table', exact: true }).click();
      await expect(table(page, 'Absences this semester')).toBeVisible();
      await checkWidths(page, 'Overview tables');

      await tab(page, 'Attendance Matrix').click();
      await expect(table(page, 'Attendance matrix').getByText('At drop threshold').first()).toBeVisible();
      await checkWidths(page, 'Attendance Matrix');

      await tab(page, 'Students').click();
      const students = table(page, 'Students');
      await expect(students.getByRole('columnheader')).toHaveCount(12);
      await expect(students.getByRole('cell', { name: longNumber, exact: true })).toHaveCSS('white-space', 'nowrap');
      for (const status of ['At drop threshold', 'At warning', 'Below warning', 'Drop failed in the SIS']) {
        await expect(students.getByText(status, { exact: true }).first()).toBeVisible();
      }
      const capture = role === 'instructor' ? async (width) => {
        await page.getByRole('region', { name: 'Students', exact: true }).scrollIntoViewIfNeeded();
        await page.screenshot({ path: testInfo.outputPath(`students-${width}-${theme}.png`) });
      } : undefined;
      await checkWidths(page, 'Students', capture);
      await students.getByRole('button', { name: longName }).click();
      const dialog = page.getByRole('dialog');
      for (const name of ['Attendance timeline', 'Drop decisions', 'Notices', 'Flagged for review in this exam', 'Manual changes']) {
        await expect(table(dialog, name)).toBeVisible();
      }
      await checkWidths(page, 'Student drawer');
      await dialog.getByRole('button', { name: 'Close' }).click();

      await tab(page, 'Exams').click();
      await table(page, 'Past exams').getByRole('button', { name: 'Open report' }).first().click();
      for (const name of ['Present at the exam', 'Absent from the exam', 'Flagged for review', 'Not tied to a seat']) {
        await expect(table(page, name)).toBeVisible();
      }
      await checkWidths(page, 'Exam lists and groups');
      await page.getByRole('button', { name: 'All students', exact: true }).click();
      const examRegister = table(page, 'Exam register');
      await examRegister.getByRole('button', { name: 'Show details' }).first().click();
      await expect(table(page, `Flagged for review: ${longName}`)).toBeVisible();
      await checkWidths(page, 'Exam register and flag details');
      await page.getByRole('button', { name: 'Back to Reports' }).click();
      await expect(table(page, 'Past exams')).toBeVisible();

      await tab(page, 'Sessions').click();
      const sessions = table(page, 'Sessions');
      await expect(sessions.getByText('ended, not finalized', { exact: true }).first()).toBeVisible();
      await sessions.getByRole('button', { name: 'View register' }).first().click();
      await expect(table(page, 'Session register').getByText('Present, overridden by an instructor')).toBeVisible();
      await checkWidths(page, 'Sessions and session register');
      await page.getByRole('button', { name: 'Back to Reports' }).click();
      await expect(table(page, 'Sessions')).toBeVisible();
      expect(errors).toEqual([]);
    });
  }
}

for (const theme of ['light', 'dark']) {
  test(`student Reports across viewports in ${theme} mode`, async ({ page }) => {
    const { errors, requests } = await routeReports(page, 'student', theme);
    await page.goto(reports);
    await expect(page.getByRole('heading', { name: 'My attendance' })).toBeVisible();
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
    await page.evaluate(() => document.fonts.ready);
    for (const label of ['My courses', 'My sessions', 'My exams']) {
      await expect(table(page, label)).toBeVisible();
    }
    await checkWidths(page, 'My attendance');
    expect(requests.some(({ path }) => path.startsWith('/api/reports/'))).toBe(false);
    expect(errors).toEqual([]);
  });
}

test('narrow controls support filtering, sorting, paging, both downloads and empty results', async ({ page }) => {
  const { requests, errors } = await routeReports(page, 'instructor', 'dark');
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto(`${reports}&tab=students`);
  const students = table(page, 'Students');
  await expect(students).toBeVisible();
  const semester = page.getByRole('combobox', { name: 'Semester', exact: true });
  const course = page.getByRole('combobox', { name: 'Course', exact: true });
  const section = page.getByRole('combobox', { name: 'Section', exact: true });
  await semester.selectOption('spring');
  await expect(page).toHaveURL(/semester=spring&course=cs/);
  await expect(course).toHaveValue('cs');
  await semester.selectOption('fall');
  await expect(page).toHaveURL(/semester=fall&course=cs/);
  await course.selectOption('math');
  await expect(page).toHaveURL(/course=math/);
  await section.selectOption('a');
  await expect(page).toHaveURL(/section=a/);
  await page.getByLabel('From', { exact: true }).fill('2026-11-30');
  await page.getByLabel('To', { exact: true }).fill('2026-11-01');
  await expect(page.getByRole('alert')).toBeVisible();
  await page.getByRole('button', { name: 'Clear dates' }).click();

  const columns = page.getByText('Columns', { exact: true });
  await columns.click();
  const options = page.getByRole('group', { name: 'Visible columns' });
  await expect(options).toBeVisible();
  const menu = await options.boundingBox();
  expect(menu.x).toBeGreaterThanOrEqual(0);
  expect(menu.x + menu.width).toBeLessThanOrEqual(320);
  await options.getByRole('checkbox', { name: 'Last seen' }).uncheck();
  await options.getByRole('checkbox', { name: 'Exam absences' }).uncheck();
  await page.keyboard.press('Escape');
  await expect(columns).toBeFocused();
  await expect(students.getByRole('columnheader')).toHaveCount(10);

  await students.getByRole('button', { name: 'Absences', exact: true }).click();
  await expect(students.getByRole('columnheader', { name: 'Absences', exact: true })).toHaveAttribute('aria-sort', 'ascending');
  await page.getByRole('combobox', { name: 'Rows per page' }).selectOption('50');
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByText('Page 2 of 3')).toBeVisible();
  await page.getByRole('combobox', { name: 'Threshold status' }).selectOption('drop');
  await page.getByRole('combobox', { name: 'Enrollment' }).selectOption('enrolled');
  const search = page.getByRole('searchbox', { name: 'Search students' });
  await search.fill('no fixture matches this');
  await expect(page.getByText('No students match.')).toBeVisible();
  await checkLayout(page);
  await search.fill('Haddad');
  await expect(students.getByRole('button', { name: longName })).toBeVisible();

  for (const [label, format] of [['Export CSV', 'csv'], ['Export Excel', 'xlsx']]) {
    const [download] = await Promise.all([
      page.waitForEvent('download'), page.getByRole('button', { name: label }).click(),
    ]);
    expect(download.suggestedFilename()).toBe(`students.${format}`);
    const { query } = requests.filter(({ path }) => path === '/api/reports/export/students').at(-1);
    expect(Object.fromEntries(query)).toMatchObject({
      course_id: 'math', semester_id: 'fall', section_id: 'a', status: 'drop',
      enrollment: 'enrolled', sort: 'absences', dir: 'asc', q: 'Haddad', format,
    });
    expect(query.get('columns').split(',')).not.toContain('last_seen');
  }

  await tab(page, 'Attendance Matrix').click();
  const matrixCell = table(page, 'Attendance matrix').getByRole('button', { name: new RegExp(`^${longName},`) }).nth(18);
  await matrixCell.focus();
  await expect(matrixCell).toHaveAttribute('aria-describedby', 'matrix-tip');
  await expect(page.getByRole('tooltip')).toBeInViewport();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('tooltip')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('large text, expanded exam evidence and shared navigation remain usable', async ({ page }) => {
  const { errors } = await routeReports(page, 'director', 'light');
  await page.setViewportSize({ width: 768, height: 900 });
  await page.goto(`${reports}&tab=exams&exam=exam-1`);
  await page.evaluate(() => { document.documentElement.style.fontSize = '150%'; });
  await expect(table(page, 'Flagged for review')).toBeVisible();
  await table(page, 'Flagged for review').getByRole('button', { name: 'Watch clip' }).first().click();
  await expect(page.getByText(/Clip processing/)).toBeVisible();
  await checkLayout(page);
  await page.getByRole('button', { name: 'All students', exact: true }).click();
  await table(page, 'Exam register').getByRole('button', { name: 'Show details' }).first().click();
  await table(page, `Flagged for review: ${longName}`).getByRole('button', { name: 'Watch clip' }).first().click();
  await expect(page.getByText(/Clip processing/)).toBeVisible();
  await checkLayout(page);
  await page.setViewportSize({ width: 1024, height: 900 });
  await checkLayout(page);

  await page.setViewportSize({ width: 1920, height: 900 });
  await page.evaluate(() => { document.documentElement.style.fontSize = ''; });
  const pageWidth = () => page.locator('main').evaluate((element) => element.getBoundingClientRect().width);
  // Since 2026-11-28 every page, Reports included, sits in one container, --page-max (80rem).
  const container = await page.evaluate(() => {
    const root = getComputedStyle(document.documentElement);
    return parseFloat(root.getPropertyValue('--page-max')) * parseFloat(root.fontSize);
  });
  expect(container).toBe(1280);
  expect(await pageWidth()).toBe(container);
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Attendance' }).click();
  const attendancePill = page.getByText('In progress', { exact: true });
  await expect(attendancePill).toHaveCSS('border-radius', '999px');
  expect(await pageWidth()).toBe(container);
  expect(errors).toEqual([]);
});

test('loading and failed reports show a single state in the table area', async ({ page }) => {
  await routeReports(page, 'instructor', 'dark');
  await page.setViewportSize({ width: 390, height: 900 });
  let finishRequest;
  const response = new Promise((resolve) => { finishRequest = resolve; });
  await page.route((url) => url.pathname === '/api/reports/students', async (route) => {
    await response;
    await route.fulfill({
      status: 503,
      json: { error: { message: 'Reports are temporarily unavailable.' } },
      headers: { 'access-control-allow-origin': '*' },
    });
  });
  await page.goto(`${reports}&tab=students`);
  const panel = page.getByRole('tabpanel');
  await expect(panel.getByRole('status')).toHaveText('Loading…');
  await expect(table(page, 'Students')).toHaveCount(0);
  await checkLayout(page);
  finishRequest();
  await expect(panel.getByRole('alert')).toHaveText('Reports are temporarily unavailable.');
  await expect(panel.getByRole('status')).toHaveCount(0);
  await expect(table(page, 'Students')).toHaveCount(0);
  await checkLayout(page);
});
