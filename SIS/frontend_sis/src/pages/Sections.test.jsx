import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { DIRECTOR_ME, mockApi, renderApp } from '../test/utils.jsx';

const COURSE = { id: 'c-1', university_id: 'uni-1', course_code: 'CS401', course_name: 'Machine Learning' };
const SEMESTER = { id: 'sem-1', university_id: 'uni-1', name: 'Fall 2026', start_date: '2026-09-14', end_date: '2026-12-31' };
const INSTRUCTOR = { id: 'i-1', user_id: 'u-i', university_id: 'uni-1', name: 'Dr. Charbel Fakhri', email: 'a@u.example', phone: null };
const students = [
  { id: 'st-1', name: 'Sara Nassar', student_number: 'S1', status: 'active' },
  { id: 'st-2', name: 'Karim Aoun', student_number: 'S2', status: 'active' },
  { id: 'st-3', name: 'Ina Active', student_number: 'S3', status: 'inactive' },
];

let state;

function api() {
  return mockApi({
    'GET /auth/me': [200, DIRECTOR_ME],
    'GET /universities/uni-1/courses': [200, [COURSE]],
    'GET /semesters': [200, [SEMESTER]],
    'GET /universities/uni-1/instructors': [200, [INSTRUCTOR]],
    'GET /universities/uni-1/students': [200, students],
    'GET /courses/c-1/sections': () => [200, state.sections],
    'POST /courses/c-1/sections': ({ body }) => {
      const created = { id: 's-new', course_id: 'c-1', ...body };
      state.sections.push(created);
      return [201, created];
    },
    'GET /sections/s-1/schedule': () => [200, state.schedule],
    'POST /sections/s-1/schedule': ({ body }) => {
      const slot = { id: `slot-${state.schedule.length + 1}`, section_id: 's-1', ...body };
      state.schedule.push(slot);
      return [201, slot];
    },
    'GET /sections/s-1/enrollments': () => [200, state.enrollments],
    'POST /sections/s-1/roster': ({ body }) => {
      const enrollment = {
        id: `e-${body.student_id}`,
        student_id: body.student_id,
        section_id: 's-1',
        enrolled_at: '2026-09-17T10:00:00.000Z',
        status: 'enrolled',
        dropped_at: null,
      };
      state.enrollments = state.enrollments.filter((e) => e.student_id !== body.student_id).concat(enrollment);
      return [201, enrollment];
    },
    'DELETE /sections/s-1/roster/st-1': () => {
      state.enrollments = state.enrollments.map((e) =>
        e.student_id === 'st-1' ? { ...e, status: 'dropped', dropped_at: '2026-09-17T11:00:00.000Z' } : e,
      );
      return [200, { success: true }];
    },
  });
}

beforeEach(() => {
  state = {
    sections: [{ id: 's-1', course_id: 'c-1', semester_id: 'sem-1', section_name: 'A', instructor_id: 'i-1', room: 'C105' }],
    schedule: [],
    enrollments: [
      { id: 'e-st-1', student_id: 'st-1', section_id: 's-1', enrolled_at: '2026-09-14T08:00:00.000Z', status: 'enrolled', dropped_at: null },
    ],
  };
});

async function openSection(user) {
  const row = (await screen.findByText('C105')).closest('tr');
  await user.click(within(row).getByRole('button', { name: 'Schedule & roster' }));
  return screen.findByRole('region', { name: 'Section CS401-A' });
}

describe('Sections page', () => {
  it('lists the chosen course’s sections with semester and instructor names', async () => {
    api();
    renderApp('/sections?course=c-1', { session: { token: 'dir' } });
    const row = (await screen.findByText('C105')).closest('tr');
    expect(row).toHaveTextContent('Fall 2026');
    expect(row).toHaveTextContent('Dr. Charbel Fakhri');
  });

  it('creates a section with an unassigned instructor and no room sent as null', async () => {
    const { calls } = api();
    renderApp('/sections?course=c-1', { session: { token: 'dir' } });
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'New section' });
    await user.type(within(form).getByLabelText('Section name'), 'B');
    await user.click(within(form).getByRole('button', { name: 'Add section' }));

    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true));
    expect(calls.find((c) => c.method === 'POST').body).toEqual({
      semester_id: 'sem-1',
      section_name: 'B',
      instructor_id: null,
      room: null,
    });
  });

  it('adds a weekly meeting time to a section', async () => {
    const { calls } = api();
    renderApp('/sections?course=c-1', { session: { token: 'dir' } });
    const user = userEvent.setup();
    const detail = await openSection(user);

    const form = within(detail).getByRole('form', { name: 'Add meeting time' });
    await user.selectOptions(within(form).getByLabelText('Day'), 'Wednesday');
    fireEvent.change(within(form).getByLabelText('Start'), { target: { value: '10:00' } });
    fireEvent.change(within(form).getByLabelText('End'), { target: { value: '11:30' } });
    await user.click(within(form).getByRole('button', { name: 'Add meeting time' }));

    const table = await within(detail).findByRole('table', { name: 'Weekly schedule' });
    expect(table).toHaveTextContent('Wednesday');
    expect(table).toHaveTextContent('10:00');
    expect(calls.find((c) => c.path === '/sections/s-1/schedule' && c.method === 'POST').body).toEqual({
      day_of_week: 'Wednesday',
      start_time: '10:00',
      end_time: '11:30',
    });
  });

  it('enrolls only active students who are not already enrolled, and drops with confirmation', async () => {
    const { calls } = api();
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderApp('/sections?course=c-1', { session: { token: 'dir' } });
    const user = userEvent.setup();
    const detail = await openSection(user);

    const enrollForm = within(detail).getByRole('form', { name: 'Enroll student' });
    const select = within(enrollForm).getByLabelText('Student');
    await waitFor(() =>
      expect([...select.options].map((o) => o.textContent)).toEqual(['Choose a student…', 'Karim Aoun (S2)']),
    );

    await user.selectOptions(select, 'st-2');
    await user.click(within(enrollForm).getByRole('button', { name: 'Enroll' }));
    const roster = await within(detail).findByRole('table', { name: 'Roster' });
    await within(roster).findByText('Karim Aoun');
    expect(calls.find((c) => c.method === 'POST' && c.path === '/sections/s-1/roster').body).toEqual({
      student_id: 'st-2',
    });

    const saraRow = within(roster).getByText('Sara Nassar').closest('tr');
    await user.click(within(saraRow).getByRole('button', { name: 'Drop' }));
    expect(window.confirm).toHaveBeenCalled();
    await waitFor(() =>
      expect(within(detail).getByText('Sara Nassar').closest('tr')).toHaveTextContent('dropped'),
    );
    expect(calls.some((c) => c.method === 'DELETE' && c.path === '/sections/s-1/roster/st-1')).toBe(true);
  });
});
