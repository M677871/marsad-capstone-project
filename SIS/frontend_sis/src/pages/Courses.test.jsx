import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { DIRECTOR_ME, mockApi, renderApp } from '../test/utils.jsx';

describe('Courses page', () => {
  it('creates a course', async () => {
    const courses = [];
    const { calls } = mockApi({
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1/courses': () => [200, courses],
      'POST /universities/uni-1/courses': ({ body }) => {
        const created = { id: 'c-1', university_id: 'uni-1', ...body, course_code: body.course_code.toUpperCase() };
        courses.push(created);
        return [201, created];
      },
    });
    renderApp('/courses', { session: { token: 'dir' } });
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'New course' });
    await user.type(within(form).getByLabelText('Course code'), 'csis222');
    await user.type(within(form).getByLabelText('Course name'), 'Data Structures');
    await user.click(within(form).getByRole('button', { name: 'Add course' }));

    expect(await screen.findByText('CSIS222')).toBeInTheDocument();
    expect(calls.find((c) => c.method === 'POST').body).toEqual({
      course_code: 'csis222',
      course_name: 'Data Structures',
    });
  });

  it('explains why a course with sections cannot be deleted', async () => {
    mockApi({
      'GET /auth/me': [200, DIRECTOR_ME],
      'GET /universities/uni-1/courses': [200, [{ id: 'c-1', university_id: 'uni-1', course_code: 'CS401', course_name: 'ML' }]],
      'DELETE /courses/c-1': [409, { error: { code: 'conflict', message: 'Delete this course’s sections first' } }],
    });
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderApp('/courses', { session: { token: 'dir' } });
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Delete' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Delete this course’s sections first');
    expect(screen.getByText('CS401')).toBeInTheDocument();
  });
});
