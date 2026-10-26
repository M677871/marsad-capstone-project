import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { DIRECTOR_ME, mockApi, renderApp } from '../test/utils.jsx';

const student = (overrides) => ({
  id: 'st-1',
  user_id: 'u-st-1',
  university_id: 'uni-1',
  name: 'Sara Nassar',
  student_number: 'S2026001',
  status: 'active',
  email: 'sara@uni.example',
  phone: null,
  ...overrides,
});

describe('Students page', () => {
  it('creates a student and sends a blank phone as null', async () => {
    const students = [student()];
    const { calls } = mockApi({
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1/students': () => [200, students],
      'POST /universities/uni-1/students': ({ body }) => {
        const created = student({ id: 'st-2', ...body, email: body.email.toLowerCase() });
        students.push(created);
        return [201, created];
      },
    });
    renderApp('/students', { session: { token: 'dir' } });
    expect(await screen.findByText('Sara Nassar')).toBeInTheDocument();

    const user = userEvent.setup();
    const form = screen.getByRole('form', { name: 'New student' });
    await user.type(within(form).getByLabelText('Name'), 'Karim Aoun');
    await user.type(within(form).getByLabelText('Student number'), 'S2026002');
    await user.type(within(form).getByLabelText('Email'), 'Karim@Uni.example');
    await user.type(within(form).getByLabelText('Initial password'), 'initial-pass');
    await user.click(within(form).getByRole('button', { name: 'Add student' }));

    expect(await screen.findByText('Karim Aoun')).toBeInTheDocument();
    const post = calls.find((c) => c.method === 'POST');
    expect(post.body).toEqual({
      name: 'Karim Aoun',
      student_number: 'S2026002',
      email: 'Karim@Uni.example',
      password: 'initial-pass',
      phone: null,
      status: 'active',
    });
    expect(post.headers.Authorization).toBe('Bearer dir');
  });

  it('shows field-level validation errors from the SIS', async () => {
    mockApi({
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1/students': [200, []],
      'POST /universities/uni-1/students': [
        400,
        {
          error: {
            code: 'validation_error',
            message: 'Request validation failed',
            details: [{ path: 'student_number', message: 'Student number already used in this university' }],
          },
        },
      ],
    });
    renderApp('/students', { session: { token: 'dir' } });
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'New student' });
    await user.type(within(form).getByLabelText('Name'), 'Dup');
    await user.type(within(form).getByLabelText('Student number'), 'S1');
    await user.type(within(form).getByLabelText('Email'), 'dup@uni.example');
    await user.type(within(form).getByLabelText('Initial password'), 'initial-pass');
    await user.type(within(form).getByLabelText(/Phone/), '+96171111111');
    await user.click(within(form).getByRole('button', { name: 'Add student' }));

    const alert = await within(form).findByRole('alert');
    expect(alert).toHaveTextContent('Request validation failed');
    expect(alert).toHaveTextContent('student_number: Student number already used in this university');
  });

  it('edits a student, deactivating them and leaving the password unchanged when blank', async () => {
    const { calls } = mockApi({
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1/students': [200, [student()]],
      'PATCH /students/st-1': ({ body }) => [200, student(body)],
    });
    renderApp('/students', { session: { token: 'dir' } });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Edit' }));
    const form = screen.getByRole('form', { name: 'Edit Sara Nassar' });
    await user.selectOptions(within(form).getByLabelText('Status'), 'inactive');
    await user.click(within(form).getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    const patch = calls.find((c) => c.method === 'PATCH');
    expect(patch.body).toEqual({
      name: 'Sara Nassar',
      student_number: 'S2026001',
      email: 'sara@uni.example',
      phone: null,
      status: 'inactive',
    });
  });
});
