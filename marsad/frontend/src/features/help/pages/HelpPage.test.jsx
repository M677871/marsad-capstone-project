import { screen, within } from '@testing-library/react';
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

async function openHelpAs(me) {
  mockApi({ 'GET /api/me': [200, me], 'GET /api/branding': [200, BRANDING] });
  renderApp('/help', { session: sisSession });
  await screen.findByText(/^Help for /);
  const contents = screen.getByRole('navigation', { name: 'Help topics' });
  return within(contents)
    .getAllByRole('link')
    .map((link) => link.textContent);
}

const topic = (name) => screen.getByRole('region', { name });

describe('Help', () => {
  it('gives an instructor the whole teaching workflow, and no director tools', async () => {
    const topics = await openHelpAs(INSTRUCTOR_ME);
    expect(topics).toEqual([
      'Signing in',
      'Dashboard',
      'Taking attendance',
      'Extra sessions',
      'Exams and proctoring',
      'Extra room cameras',
      'Absence warnings and drop decisions',
      'Notifications',
      'Reports',
      'Privacy',
      'If something is not working',
    ]);
    expect(screen.queryByRole('region', { name: 'Director tools' })).not.toBeInTheDocument();
  });

  it('adds the director tools for a director', async () => {
    const topics = await openHelpAs(DIRECTOR_ME);
    expect(topics).toContain('Director tools');
    expect(topic('Director tools')).toHaveTextContent(/3 to 5 photos/);
    expect(topic('Director tools')).toHaveTextContent(/photos themselves are never stored/);
  });

  it('gives a student only what concerns them', async () => {
    const topics = await openHelpAs(STUDENT_ME);
    expect(topics).toEqual(['Signing in', 'Your attendance', 'Privacy', 'If something is not right']);
    expect(topic('Your attendance')).toHaveTextContent(/only yours/);
    expect(screen.queryByText(/Finalize attendance/)).not.toBeInTheDocument();
  });

  it('says a session counts only once it is finalized', async () => {
    await openHelpAs(INSTRUCTOR_ME);
    const attendance = topic('Taking attendance');
    expect(attendance).toHaveTextContent(/Ending decides nothing/);
    expect(attendance).toHaveTextContent(/only then do those absences count/);
  });

  it('states the drop order the platform enforces: the SIS first, then Mrsad', async () => {
    await openHelpAs(INSTRUCTOR_ME);
    const automation = topic('Absence warnings and drop decisions');
    expect(automation).toHaveTextContent(/drops the student in the SIS first and only then in Mrsad/);
    expect(automation).toHaveTextContent(/nothing changes in Mrsad/);
    expect(automation).toHaveTextContent(/never emailed/);
  });

  it('never describes a proctoring flag as an accusation', async () => {
    await openHelpAs(DIRECTOR_ME);
    const exams = topic('Exams and proctoring');
    expect(exams).toHaveTextContent(/not a conclusion/);
    expect(exams).toHaveTextContent(/Only you decide/);
    expect(document.body).not.toHaveTextContent(/cheat|violation|caught/i);
  });

  it('never claims more than the platform does', async () => {
    await openHelpAs(DIRECTOR_ME);
    // Nothing unbuilt is described, and nothing is left as a placeholder.
    expect(document.body).not.toHaveTextContent(/not available yet|coming soon|later phase/i);
    // Changed with evidence clips: lectures still store nothing, but exams now keep a clip of each
    // flagged moment. The page must say exactly that — no more reassuring than the truth.
    expect(topic('Privacy')).toHaveTextContent(/Lectures store no video or image/);
    expect(topic('Privacy')).toHaveTextContent(/a short clip of that moment is kept/);
    expect(topic('Privacy')).toHaveTextContent(/never emailed or sent by WhatsApp/);
  });

  it('links each contents entry to its topic', async () => {
    await openHelpAs(INSTRUCTOR_ME);
    const contents = screen.getByRole('navigation', { name: 'Help topics' });
    for (const link of within(contents).getAllByRole('link')) {
      const target = document.getElementById(link.getAttribute('href').slice(1));
      expect(target).toHaveTextContent(link.textContent);
    }
  });
});
