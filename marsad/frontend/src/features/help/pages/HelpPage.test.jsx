import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import {
  BRANDING,
  DIRECTOR_ME,
  INSTRUCTOR_ME,
  STUDENT_ME,
  mockApi,
  renderApp,
  sisSession,
} from '../../../test/utils.jsx';
import { FAQ } from '../data/faq.jsx';
import { GUIDES } from '../data/troubleshooting.jsx';
import { TOPICS } from '../data/topics.jsx';

const routes = (me) => ({ 'GET /api/me': [200, me], 'GET /api/branding': [200, BRANDING] });

// Opens Help (loaded lazily) at a hash and waits for its page heading.
async function openHelp(me, hash = '', heading = 'Help') {
  const { calls } = mockApi(routes(me));
  const { unmount } = renderApp(`/help${hash}`, { session: sisSession });
  await screen.findByRole('heading', { level: 1, name: heading });
  return { calls, unmount, user: userEvent.setup() };
}

const tileTopics = (category) => {
  const tile = screen.getByRole('article', { name: category });
  return within(tile).getAllByRole('link').map((link) => link.textContent);
};

describe('Contact and privacy', () => {
  it('shows a director the contact details in Help and on their own page', async () => {
    await openHelp(DIRECTOR_ME, '#contact', 'Contact us');
    expect(screen.getByRole('link', { name: 'support@marsad.example' })).toHaveAttribute(
      'href',
      'mailto:support@marsad.example',
    );
    expect(screen.getByText('+961 1 000 000')).toBeInTheDocument();
  });

  it('keeps the contact details from an instructor, even under other roles and by link', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME);
    await user.click(screen.getByRole('button', { name: 'Topics for other roles' }));
    expect(screen.queryByRole('link', { name: /Contact us/ })).not.toBeInTheDocument();
    expect(screen.queryByText('support@marsad.example')).not.toBeInTheDocument();
  });

  it('sends an instructor who follows a contact link to Help’s front page', async () => {
    await openHelp(INSTRUCTOR_ME, '#contact', 'Help');
    expect(screen.queryByText('support@marsad.example')).not.toBeInTheDocument();
  });

  it('opens the Privacy and Contact pages for a director', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/contact', { session: sisSession });
    expect(await screen.findByRole('heading', { level: 1, name: 'Contact us' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '+961 1 000 000' })).toHaveAttribute('href', 'tel:+9611000000');
  });

  it('opens the Privacy page for every role', async () => {
    for (const me of [DIRECTOR_ME, INSTRUCTOR_ME, STUDENT_ME]) {
      mockApi(routes(me));
      const { unmount } = renderApp('/privacy', { session: sisSession });
      expect(await screen.findByRole('heading', { level: 1, name: 'Privacy' })).toBeInTheDocument();
      unmount();
    }
  });

  it('sends an instructor from the Contact page to the dashboard', async () => {
    mockApi({
      ...routes(INSTRUCTOR_ME),
      'GET /api/dashboard/today': [200, { sessions: [] }],
      'GET /api/drop-prompts': [200, []],
    });
    renderApp('/contact', { session: sisSession });
    expect(await screen.findByRole('heading', { level: 1, name: /Good/ })).toBeInTheDocument();
  });
});

describe('Help Center home', () => {
  it('gives an instructor their own topics by category, with director tools kept to the end', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME);
    expect(screen.getByText(/^Help for instructors\./)).toBeInTheDocument();
    expect(tileTopics('Attendance')).toEqual([
      'Take attendance',
      'Extra sessions',
      'Absence warnings and drop decisions',
    ]);
    expect(tileTopics('Exams & Proctoring')).toEqual(['Run an exam', 'Review a flag and its clip', 'Extra room cameras']);
    expect(tileTopics('Reports')).toEqual(['Reports']);
    expect(screen.queryByRole('article', { name: 'Director tools' })).not.toBeInTheDocument();

    const others = screen.getByRole('button', { name: 'Topics for other roles' });
    expect(others).toHaveAttribute('aria-expanded', 'false');
    await user.click(others);
    expect(others).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('link', { name: /Face enrollment/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /How your attendance is taken/ })).toBeInTheDocument();
  });

  it('adds the director tools and the contact details for a director', async () => {
    await openHelp(DIRECTOR_ME);
    expect(tileTopics('Director tools')).toEqual(['Face enrollment', 'Absence thresholds']);
    expect(tileTopics('Account')).toContain('Contact us');
  });

  it('gives a student only what concerns them up front', async () => {
    await openHelp(STUDENT_ME);
    expect(screen.getByText(/^Help for students\./)).toBeInTheDocument();
    expect(tileTopics('Attendance')).toEqual(['How your attendance is taken']);
    expect(tileTopics('Reports')).toEqual(['Your record']);
    expect(screen.queryByRole('article', { name: 'Exams & Proctoring' })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Practice safely' })).not.toBeInTheDocument();
  });

  it('offers a getting-started path whose every step opens a topic', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME);
    const path = screen.getByRole('region', { name: 'Getting started' });
    const steps = within(path).getAllByRole('link');
    expect(steps.map((link) => link.textContent)).toEqual([
      '1Sign in',
      '2Read your dashboard',
      '3Take attendance',
      '4Run an exam',
      '5Check your reports',
    ]);
    await user.click(steps[2]);
    expect(await screen.findByRole('heading', { level: 1, name: 'Take attendance' })).toBeInTheDocument();
  });
});

describe('Help search', () => {
  it('finds a topic instantly, marks the matching words, and opens it with the keyboard', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME);
    const search = screen.getByRole('combobox', { name: 'Search Help' });
    await user.type(search, 'finalize');

    const results = screen.getByRole('listbox', { name: 'Search results' });
    const options = within(results).getAllByRole('option');
    expect(options.length).toBeGreaterThan(0);
    expect(options[0]).toHaveAttribute('aria-selected', 'true');
    expect(within(results).getAllByText(/finalize/i, { selector: 'mark' }).length).toBeGreaterThan(0);

    await user.keyboard('{Enter}');
    expect(await screen.findByRole('heading', { level: 1 })).toHaveFocus();
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });

  it('says when nothing matches', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME);
    await user.type(screen.getByRole('combobox', { name: 'Search Help' }), 'zzzqx');
    expect(screen.getByText(/Nothing matches “zzzqx”/)).toBeInTheDocument();
  });

  it('focuses the search with / or Ctrl+K, but never steals a / you are typing', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME, '#faq', 'Frequently asked questions');
    const search = screen.getByRole('combobox', { name: 'Search Help' });
    document.body.focus();
    fireEvent.keyDown(document.body, { key: '/' });
    expect(search).toHaveFocus();

    const filter = screen.getByLabelText('Filter the questions');
    await user.click(filter);
    await user.keyboard('a/b');
    expect(filter).toHaveValue('a/b');
    expect(filter).toHaveFocus();

    fireEvent.keyDown(filter, { key: 'k', ctrlKey: true });
    expect(search).toHaveFocus();
  });

  it('finds another role’s topic but labels whose it is', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME);
    await user.type(screen.getByRole('combobox', { name: 'Search Help' }), 'twins');
    const results = screen.getByRole('listbox', { name: 'Search results' });
    expect(within(results).getAllByText('For directors').length).toBeGreaterThan(0);
  });
});

describe('Help deep links', () => {
  it('opens a topic from its own address', async () => {
    await openHelp(INSTRUCTOR_ME, '#take-attendance', 'Take attendance');
  });

  it('still opens the old single-page anchors', async () => {
    await openHelp(INSTRUCTOR_ME, '#help-attendance', 'Take attendance');
  });

  it('falls back to the front page for an address it does not know', async () => {
    await openHelp(INSTRUCTOR_ME, '#no-such-topic', 'Help');
  });

  it('marks a topic that is for another role', async () => {
    await openHelp(INSTRUCTOR_ME, '#face-enrollment', 'Face enrollment');
    expect(screen.getByText('For directors')).toBeInTheDocument();
  });
});

describe('Help topics', () => {
  it('teaches one step at a time, then offers a knowledge check with instant feedback', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME, '#take-attendance', 'Take attendance');
    const tutorial = screen.getByRole('region', { name: 'Take attendance, step by step' });
    expect(within(tutorial).getByText('Step 1 of 6')).toBeInTheDocument();
    expect(within(tutorial).getByRole('button', { name: 'Previous' })).toBeDisabled();

    await user.click(within(tutorial).getByRole('button', { name: 'Next' }));
    expect(within(tutorial).getByText('Step 2 of 6')).toBeInTheDocument();
    expect(within(tutorial).getByRole('heading', { name: 'Start the camera' })).toHaveFocus();
    expect(within(tutorial).getByText('Start camera', { selector: 'strong' })).toBeInTheDocument();
    await user.click(within(tutorial).getByRole('button', { name: 'Previous' }));
    expect(within(tutorial).getByText('Step 1 of 6')).toBeInTheDocument();

    for (let step = 1; step < 6; step += 1) await user.click(within(tutorial).getByRole('button', { name: 'Next' }));
    await user.click(within(tutorial).getByRole('button', { name: 'Finish' }));
    await user.click(within(tutorial).getByRole('button', { name: 'Check what you learned' }));

    const first = within(tutorial).getByRole('group', { name: /AI · unreviewed/ });
    await user.click(within(first).getByRole('button', { name: /Yes, the camera’s mark is final/ }));
    expect(within(first).getByText('Not quite.')).toBeInTheDocument();
    const second = within(tutorial).getByRole('group', { name: /start counting/ });
    await user.click(within(second).getByRole('button', { name: 'When you click Finalize attendance' }));
    expect(within(second).getByText('Correct.')).toBeInTheDocument();
  });

  it('draws the finalization, exam and absence workflows as ordered steps', async () => {
    await openHelp(INSTRUCTOR_ME, '#take-attendance', 'Take attendance');
    const finalize = screen.getByRole('region', { name: 'From the camera to a final register' });
    const labels = [...finalize.querySelectorAll('.hc-node-label')].map((node) => node.textContent);
    expect(labels.at(0)).toBe('Take attendance');
    expect(labels.at(-2)).toBe('Finalize attendance');
    expect(labels.at(-1)).toBe('Attendance finalized');

    mockApi(routes(INSTRUCTOR_ME));
    renderApp('/help#absence-automation', { session: sisSession });
    const automation = await screen.findByRole('region', { name: 'From an absence to a drop decision' });
    expect(automation).toHaveTextContent(/Drop in the SIS first/);
    expect(automation).toHaveTextContent(/Nothing changes in Marsad/);
    expect(automation).toHaveTextContent(/Attendance reminder/);
  });

  it('keeps the full original text under Full details', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME, '#take-attendance', 'Take attendance');
    const details = screen.getByRole('button', { name: 'Full details' });
    expect(details).toHaveAttribute('aria-expanded', 'false');
    await user.click(details);
    expect(details).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/Ending decides nothing/)).toBeVisible();
    expect(screen.getByText(/only then do those absences count/)).toBeVisible();
  });

  it('still says everything the old Help said that matters most', async () => {
    const view = await openHelp(DIRECTOR_ME, '#absence-automation', 'Absence warnings and drop decisions');
    expect(document.body).toHaveTextContent(/drops the student in the SIS first and only then in Marsad/);
    expect(document.body).toHaveTextContent(/nothing changes in Marsad/);
    expect(document.body).toHaveTextContent(/never emailed/);

    view.unmount();
    await openHelp(DIRECTOR_ME, '#face-enrollment', 'Face enrollment');
    expect(document.body).toHaveTextContent(/3 to 5 photos/);
    expect(document.body).toHaveTextContent(/photos themselves are never stored/);
  });

  it('keeps every original topic reachable for the roles it was written for', async () => {
    const expected = {
      student: ['signing-in', 'your-attendance', 'your-record', 'privacy'],
      instructor: ['take-attendance', 'extra-sessions', 'run-exam', 'review-flags', 'room-cameras', 'absence-automation', 'notifications', 'reports'],
      director: ['face-enrollment', 'absence-thresholds', 'contact'],
    };
    for (const [role, ids] of Object.entries(expected)) {
      for (const id of ids) expect(TOPICS.find((topic) => topic.id === id)?.roles).toContain(role);
    }
  });
});

describe('Help FAQ and troubleshooting', () => {
  it('opens and closes questions, and filters them', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME, '#faq', 'Frequently asked questions');
    const question = screen.getByRole('button', { name: 'Are drop decisions emailed?' });
    expect(question).toHaveAttribute('aria-expanded', 'false');
    await user.click(question);
    expect(question).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/They are asked inside Marsad only/)).toBeVisible();

    await user.type(screen.getByLabelText('Filter the questions'), 'clip');
    expect(screen.queryByRole('button', { name: 'Are drop decisions emailed?' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Who can watch an exam clip/ })).toBeInTheDocument();
    expect(screen.getByText('clip', { selector: 'mark' })).toBeInTheDocument();
  });

  it('opens the question a link points to', async () => {
    await openHelp(INSTRUCTOR_ME, '#faq-sis-down', 'Frequently asked questions');
    expect(screen.getByRole('button', { name: /SIS is down/ })).toHaveAttribute('aria-expanded', 'true');
  });

  it('walks a problem to its fix, and lets you change an answer', async () => {
    const { user } = await openHelp(INSTRUCTOR_ME, '#trouble-camera', 'The camera does not start');
    await user.click(screen.getByRole('button', { name: /No, it never asked/ }));
    await user.click(screen.getByRole('button', { name: /^No/ }));
    expect(screen.getByText(/Browsers only allow cameras on secure \(https\) pages/)).toBeInTheDocument();

    const answers = screen.getByRole('list', { name: 'Your answers so far' });
    await user.click(within(answers).getAllByRole('button', { name: 'Change' })[0]);
    await user.click(screen.getByRole('button', { name: /Yes, and I blocked it/ }));
    expect(screen.getByText(/Allow camera access in the browser.s site settings/)).toBeInTheDocument();
  });

  it('ends every troubleshooting path in a solution', () => {
    for (const guide of GUIDES) {
      const seen = new Set();
      const walk = (id) => {
        const node = guide.nodes[id];
        expect(node, `${guide.id} → ${id}`).toBeDefined();
        if (seen.has(id)) return;
        seen.add(id);
        if (!node.solution) node.options.forEach((option) => walk(option.next));
      };
      walk(guide.start);
    }
    for (const item of FAQ) expect(TOPICS.some((topic) => topic.id === item.topic)).toBe(true);
  });
});

describe('Help practice mode', () => {
  it('takes attendance on a pretend class without a single request', async () => {
    const { calls, user } = await openHelp(INSTRUCTOR_ME, '#practice-attendance', 'Practice: take attendance');
    expect(screen.getByText('Practice: no real data is changed.')).toBeInTheDocument();
    await waitFor(() => expect(calls.length).toBeGreaterThan(0));
    const before = calls.length;

    await user.click(screen.getByRole('button', { name: 'Take attendance' }));
    await user.click(screen.getByRole('button', { name: 'Start camera' }));
    const present = screen.getByRole('table', { name: 'Practice present' });
    expect(within(present).getAllByText('AI · unreviewed')).toHaveLength(3);
    await user.click(within(present).getAllByRole('button', { name: 'Confirm' })[0]);
    expect(within(present).getByText('AI · confirmed')).toBeInTheDocument();
    const suggestions = screen.getByRole('table', { name: 'Practice suggestions' });
    await user.click(within(suggestions).getByRole('button', { name: 'Mark present' }));
    await user.click(within(screen.getByRole('table', { name: 'Practice not seen yet' })).getAllByRole('button', { name: 'Mark present' })[0]);
    await user.click(screen.getByRole('button', { name: 'End session' }));
    expect(screen.getByText('Ended — not finalized')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Finalize attendance' }));
    expect(screen.getByText(/5 present and 1 absent/)).toBeInTheDocument();

    expect(calls.slice(before)).toEqual([]);
  });

  it('reviews a pretend flag without a single request, and never accuses', async () => {
    const { calls, user } = await openHelp(INSTRUCTOR_ME, '#practice-flag', 'Practice: review a flag');
    await waitFor(() => expect(calls.length).toBeGreaterThan(0));
    const before = calls.length;

    await user.click(screen.getByRole('button', { name: 'Acknowledge' }));
    expect(screen.getByText(/The flag itself is still unreviewed/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Watch clip/ }));
    expect(screen.getByRole('img', { name: /Drawing of a seat/ })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.getByText('All reviewed')).toBeInTheDocument();
    expect(screen.getByText(/A dismissed flag’s clip is deleted sooner/)).toBeInTheDocument();

    expect(calls.slice(before)).toEqual([]);
    expect(document.body).not.toHaveTextContent(/cheat|violation|caught|guilty/i);
  });
});

describe('Help, every page of it', () => {
  it('never accuses and never promises what the platform does not do', async () => {
    const pages = [
      '',
      ...TOPICS.map((topic) => `#${topic.id}`),
      '#faq',
      '#troubleshooting',
      ...GUIDES.map((guide) => `#${guide.id}`),
      '#practice-attendance',
      '#practice-flag',
    ];
    for (const hash of pages) {
      mockApi(routes(DIRECTOR_ME));
      const { unmount } = renderApp(`/help${hash}`, { session: sisSession });
      await screen.findByRole('heading', { level: 1 });
      expect(document.body, hash).not.toHaveTextContent(/cheat|violation|caught|guilty/i);
      expect(document.body, hash).not.toHaveTextContent(/not available yet|coming soon|later phase|lorem/i);
      unmount();
    }
  });
});
