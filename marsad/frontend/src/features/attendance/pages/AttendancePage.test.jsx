import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import {
  BRANDING,
  INSTRUCTOR_ME,
  SESSION,
  STUDENT_ME,
  mockApi,
  renderApp,
  sisSession,
} from '../../../test/utils.jsx';

const SECTIONS = [
  {
    id: 's-1',
    sis_section_id: 'S1',
    section_name: 'A',
    room: 'B201',
    course: { id: 'c-1', sis_course_id: 'C1', course_code: 'CSIS222', course_name: 'Data Structures' },
    semester: { id: 'sem-1', name: 'Fall 2026', start_date: '2026-09-14', end_date: '2026-12-31' },
    instructor: { id: 'i-1', name: 'Dr. Ahmad Khalil' },
  },
];

const base = {
  'GET /api/me': [200, INSTRUCTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/sections': [200, SECTIONS],
  'GET /api/adhoc-sessions': [200, []],
};

const noSession = { now: '2026-09-26T09:00:00Z', timezone: 'Asia/Beirut', session: null, other_matches: 0 };

describe('Attendance auto-detection', () => {
  it('shows only the session happening now, with no course picker', async () => {
    mockApi({
      ...base,
      'GET /api/attendance/current': [
        200,
        { now: '2026-09-21T05:15:00Z', timezone: 'Asia/Beirut', session: SESSION, other_matches: 0 },
      ],
    });
    renderApp('/attendance', { session: sisSession });

    const card = (await screen.findByText(/CSIS222 — Data Structures/)).closest('.card');
    expect(card).toHaveTextContent('08:00–09:30');
    expect(card).toHaveTextContent('Sections A, B');
    // The only select on the page belongs to the extra-session form, not a course picker.
    const selects = screen.getAllByRole('combobox');
    expect(selects).toHaveLength(1);
    expect(selects[0]).toHaveAccessibleName('Course and section');
    // The only thing offered is taking attendance for that one detected session.
    expect(within(card).getByRole('button', { name: 'Take attendance' })).toBeInTheDocument();
  });

  it('says plainly when nothing is scheduled right now', async () => {
    mockApi({ ...base, 'GET /api/attendance/current': [200, noSession] });
    renderApp('/attendance', { session: sisSession });
    expect(await screen.findByText('There is no session scheduled right now.')).toBeInTheDocument();
  });

  it('tells students that attendance is automatic and asks the API for nothing', async () => {
    const { calls } = mockApi({
      ...base,
      'GET /api/me': [200, STUDENT_ME],
    });
    renderApp('/attendance', { session: sisSession });
    expect(await screen.findByText(/recorded automatically/)).toBeInTheDocument();
    expect(calls.some((c) => c.path === '/api/attendance/current')).toBe(false);
  });
});

describe('extra sessions', () => {
  it('creates one for a section the instructor teaches and refreshes the lists', async () => {
    const adhoc = [];
    const { calls } = mockApi({
      ...base,
      'GET /api/attendance/current': [200, noSession],
      'GET /api/adhoc-sessions': () => [200, adhoc],
      'POST /api/adhoc-sessions': ({ body }) => {
        const created = {
          id: 'a-1',
          course: SECTIONS[0].course,
          section: { id: 's-1', section_name: 'A', room: 'B201' },
          instructor: SECTIONS[0].instructor,
          date: body.date,
          start_time: body.start_time,
          end_time: body.end_time,
          created_at: '2026-09-17T00:00:00Z',
        };
        adhoc.push(created);
        return [201, created];
      },
    });
    renderApp('/attendance', { session: sisSession });

    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Create extra session' });
    await within(form).findByRole('option', { name: /CSIS222-A/ });
    await user.selectOptions(within(form).getByLabelText('Course and section'), 's-1');
    await user.clear(within(form).getByLabelText('Date'));
    await user.type(within(form).getByLabelText('Date'), '2026-09-26');
    await user.type(within(form).getByLabelText('Start'), '10:00');
    await user.type(within(form).getByLabelText('End'), '11:30');
    await user.click(within(form).getByRole('button', { name: 'Add extra session' }));

    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true));
    expect(calls.find((c) => c.method === 'POST').body).toEqual({
      section_id: 's-1',
      date: '2026-09-26',
      start_time: '10:00',
      end_time: '11:30',
    });
    // Shown as a day a person reads ("Sat, Sep 26"), not the ISO date.
    expect(await screen.findByRole('cell', { name: /Sep 26/ })).toBeInTheDocument();
  });

  it('shows the API error when the session is refused', async () => {
    mockApi({
      ...base,
      'GET /api/attendance/current': [200, noSession],
      'POST /api/adhoc-sessions': [
        422,
        { error: { code: 'date_in_past', message: 'An extra session cannot be created in the past' } },
      ],
    });
    renderApp('/attendance', { session: sisSession });

    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Create extra session' });
    await within(form).findByRole('option', { name: /CSIS222-A/ });
    await user.selectOptions(within(form).getByLabelText('Course and section'), 's-1');
    await user.clear(within(form).getByLabelText('Date'));
    await user.type(within(form).getByLabelText('Date'), '2020-01-01');
    await user.type(within(form).getByLabelText('Start'), '10:00');
    await user.type(within(form).getByLabelText('End'), '11:30');
    await user.click(within(form).getByRole('button', { name: 'Add extra session' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('cannot be created in the past');
  });
});
