import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import {
  BRANDING,
  DIRECTOR_ME,
  INSTRUCTOR_ME,
  mockApi,
  renderApp,
  sisSession,
} from '../../../test/utils.jsx';

const STUDENTS = {
  current_model_version: 'c'.repeat(64),
  stale_students: 0,
  students: [
    {
      student: {
        id: 'st-1',
        sis_student_id: 'ST1',
        name: 'Sara Nassar',
        student_number: 'S001',
        email: 'sara@u.example',
      },
      photo_count: 0,
      model_version: null,
      matches_current_model: false,
    },
    {
      student: {
        id: 'st-2',
        sis_student_id: 'ST2',
        name: 'Omar Haddad',
        student_number: 'S002',
        email: 'omar@u.example',
      },
      photo_count: 3,
      model_version: 'c'.repeat(64),
      matches_current_model: true,
    },
  ],
};

const base = {
  'GET /api/me': [200, DIRECTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/students': [200, STUDENTS],
};

const jpeg = (name) => new File([new Uint8Array([1, 2, 3])], name, { type: 'image/jpeg' });

async function pickStudent(user, label = /Sara Nassar/) {
  const select = await screen.findByLabelText('Student');
  // The list arrives from GET /api/students, so the option does not exist on first render.
  const option = await within(select).findByRole('option', { name: label });
  await user.selectOptions(select, option);
  return select;
}

describe('face enrollment', () => {
  it('is reachable from the user menu for a director only', async () => {
    mockApi({ ...base, 'GET /api/dashboard/today': [200, { sessions: [] }] });
    renderApp('/dashboard', { session: sisSession });
    // The header keeps to the five nav items; a director's tools live in the user menu.
    const trigger = await screen.findByRole('button', { name: /Dana Director/ });
    expect(screen.queryByRole('link', { name: 'Face enrollment' })).not.toBeInTheDocument();
    await userEvent.setup().click(trigger);
    expect(await screen.findByRole('link', { name: 'Face enrollment' })).toBeInTheDocument();
  });

  it('is not offered to an instructor', async () => {
    mockApi({
      ...base,
      'GET /api/me': [200, INSTRUCTOR_ME],
      'GET /api/dashboard/today': [200, { sessions: [] }],
    });
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('navigation', { name: 'Main' });
    expect(screen.queryByRole('link', { name: 'Face enrollment' })).not.toBeInTheDocument();
  });

  it('tells a non-director the page is not theirs', async () => {
    mockApi({ ...base, 'GET /api/me': [200, INSTRUCTOR_ME] });
    renderApp('/enrollment', { session: sisSession });
    expect(await screen.findByText('Only a director can enroll students.')).toBeInTheDocument();
  });

  it('says plainly that photos are not kept', async () => {
    mockApi(base);
    renderApp('/enrollment', { session: sisSession });
    expect(
      await screen.findByText(/Mrsad stores the signature, never the image/),
    ).toBeInTheDocument();
  });

  it('shows who is already enrolled', async () => {
    mockApi(base);
    renderApp('/enrollment', { session: sisSession });
    const select = await screen.findByLabelText('Student');
    const option = await within(select).findByRole('option', { name: /Omar Haddad/ });
    expect(option).toHaveTextContent('enrolled: 3 photos');
  });

  it('uploads the captured photos as multipart and reports success', async () => {
    const { calls } = mockApi({
      ...base,
      'POST /api/students/st-1/face-enrollment': [
        201,
        { student_id: 'st-1', photos_accepted: 3, model_version: 'c'.repeat(64), consistency: 0.94 },
      ],
    });
    renderApp('/enrollment', { session: sisSession });
    const user = userEvent.setup();
    await pickStudent(user);

    await user.upload(screen.getByLabelText('Use existing photos'), [
      jpeg('one.jpg'),
      jpeg('two.jpg'),
      jpeg('three.jpg'),
    ]);
    await user.click(screen.getByRole('button', { name: /Enroll Sara Nassar/ }));

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Enrolled from 3 photos. The photos themselves were discarded.',
    );
    const post = calls.find((call) => call.method === 'POST');
    expect(post.path).toBe('/api/students/st-1/face-enrollment');
    expect(post.form.getAll('photos')).toHaveLength(3);
    // The browser must set the multipart boundary itself.
    expect(post.headers['Content-Type']).toBeUndefined();
  });

  it('will not submit fewer than three photos', async () => {
    mockApi(base);
    renderApp('/enrollment', { session: sisSession });
    const user = userEvent.setup();
    await pickStudent(user);

    await user.upload(screen.getByLabelText('Use existing photos'), [jpeg('one.jpg')]);
    expect(screen.getByRole('button', { name: /Enroll Sara Nassar/ })).toBeDisabled();
    expect(screen.getByText('At least 3 photos are needed.')).toBeInTheDocument();
  });

  it('names the photo the server refused, counting from one', async () => {
    mockApi({
      ...base,
      'POST /api/students/st-1/face-enrollment': [
        422,
        {
          error: {
            code: 'photos_rejected',
            message: 'Some photos could not be used for enrollment',
            details: {
              photos: [
                { index: 1, code: 'no_face_detected', message: 'No face was detected in this photo' },
              ],
            },
          },
        },
      ],
    });
    renderApp('/enrollment', { session: sisSession });
    const user = userEvent.setup();
    await pickStudent(user);
    await user.upload(screen.getByLabelText('Use existing photos'), [
      jpeg('one.jpg'),
      jpeg('two.jpg'),
      jpeg('three.jpg'),
    ]);
    await user.click(screen.getByRole('button', { name: /Enroll Sara Nassar/ }));

    expect(
      await screen.findByText('Photo 2: No face was detected in this photo'),
    ).toBeInTheDocument();
  });

  it('reports a model that is not loaded instead of blaming the photos', async () => {
    mockApi({
      ...base,
      'POST /api/students/st-1/face-enrollment': [
        503,
        {
          error: {
            code: 'model_unavailable',
            message: 'face recognition checkpoint not found at ../ML/finetuned.pth',
          },
        },
      ],
    });
    renderApp('/enrollment', { session: sisSession });
    const user = userEvent.setup();
    await pickStudent(user);
    await user.upload(screen.getByLabelText('Use existing photos'), [
      jpeg('one.jpg'),
      jpeg('two.jpg'),
      jpeg('three.jpg'),
    ]);
    await user.click(screen.getByRole('button', { name: /Enroll Sara Nassar/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent('checkpoint not found');
  });

  it('warns up front when a checkpoint change left students unrecognisable', async () => {
    // D-ML-12: after a model switch these students are not mis-recognised, they are simply not
    // recognised — so the director has to be told rather than left to notice.
    mockApi({ ...base, 'GET /api/students': [200, { ...STUDENTS, stale_students: 2 }] });
    renderApp('/enrollment', { session: sisSession });
    expect(await screen.findByRole('alert')).toHaveTextContent(
      '2 students were enrolled with a different face model and cannot be recognised until enrolled again.',
    );
  });

  it('shows no such warning when every enrollment is on the current model', async () => {
    mockApi(base);
    renderApp('/enrollment', { session: sisSession });
    await screen.findByLabelText('Student');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('warns that embeddings from an older model must be redone', async () => {
    mockApi({
      ...base,
      'GET /api/students': [
        200,
        {
          current_model_version: 'c'.repeat(64),
          students: [
            {
              ...STUDENTS.students[1],
              model_version: 'd'.repeat(64),
              matches_current_model: false,
            },
          ],
        },
      ],
    });
    renderApp('/enrollment', { session: sisSession });
    await pickStudent(userEvent.setup(), /Omar Haddad/);
    expect(
      await screen.findByText(/Enrolled with a different model — re-enroll/),
    ).toBeInTheDocument();
  });

  it('discards captures when the director switches student', async () => {
    mockApi(base);
    renderApp('/enrollment', { session: sisSession });
    const user = userEvent.setup();
    await pickStudent(user);
    await user.upload(screen.getByLabelText('Use existing photos'), [
      jpeg('one.jpg'),
      jpeg('two.jpg'),
      jpeg('three.jpg'),
    ]);
    expect(await screen.findByAltText('Capture 1')).toBeInTheDocument();

    await pickStudent(user, /Omar Haddad/);
    await waitFor(() => expect(screen.queryByAltText('Capture 1')).not.toBeInTheDocument());
  });

  it('explains why the camera will not start instead of showing a dead rectangle', async () => {
    mockApi(base);
    renderApp('/enrollment', { session: sisSession });
    const user = userEvent.setup();
    await pickStudent(user);
    // jsdom has no navigator.mediaDevices, which is the same situation as a page served over
    // plain HTTP from a non-localhost host.
    await user.click(screen.getByRole('button', { name: 'Start camera' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/camera/i);
  });
});
