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

const SECTIONS = [
  {
    id: 's-1',
    section_name: 'A',
    room: 'B201',
    course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
    semester: { id: 'sem-1', name: 'Fall 2026' },
  },
  {
    id: 's-2',
    section_name: 'B',
    room: 'B202',
    course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
    semester: { id: 'sem-1', name: 'Fall 2026' },
  },
];

const CONFIG = {
  course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
  warning_threshold: 3,
  drop_threshold: 6,
  re_ask_interval: 1,
  is_default: true,
  updated_by: null,
  updated_at: null,
};

const PROMPT = {
  id: 'p-1',
  student_id: 'st-1',
  student_name: 'Sara Nassar',
  student_number: 'S001',
  course: { id: 'c-1', course_code: 'CSIS222', course_name: 'Data Structures' },
  section_id: 's-1',
  section_name: 'A',
  absence_count: 6,
  status: 'pending',
  message: 'Sara Nassar has reached 6 absences in Data Structures. Drop this student from the course?',
  last_error: null,
  created_at: '2026-09-21T09:00:00Z',
};

const base = (extra = {}) => ({
  'GET /api/me': [200, DIRECTOR_ME],
  'GET /api/branding': [200, BRANDING],
  'GET /api/sections': [200, SECTIONS],
  'GET /api/dashboard/today': [200, { sessions: [] }],
  'GET /api/drop-prompts': [200, []],
  'GET /api/notifications': [200, []],
  'GET /api/notifications/channels': [
    200,
    [
      { name: 'email', configured: false, missing: 'SMTP_HOST, SMTP_FROM not set' },
      { name: 'whatsapp', configured: false, missing: 'TWILIO_ACCOUNT_SID not set' },
    ],
  ],
  'GET /api/courses/c-1/automation-config': [200, CONFIG],
  ...extra,
});

describe('absence automation settings', () => {
  it('is director-only: an instructor is sent to the dashboard and never sees it', async () => {
    const { calls } = mockApi(base({ 'GET /api/me': [200, INSTRUCTOR_ME] }));
    renderApp('/course-settings', { session: sisSession });
    expect(await screen.findByRole('heading', { level: 1, name: /Good/ })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Absence automation' })).not.toBeInTheDocument();
    expect(calls.some((call) => call.path.includes('automation-config'))).toBe(false);
  });

  it('lists each course once, not each section', async () => {
    mockApi(base());
    renderApp('/course-settings', { session: sisSession });
    const select = await screen.findByLabelText('Course');
    await within(select).findByRole('option', { name: /CSIS222/ });
    const options = within(select).getAllByRole('option');
    expect(options.map((option) => option.textContent)).toEqual([
      'Select a course…',
      'CSIS222 — Data Structures',
    ]);
  });

  it('says what each threshold will actually do', async () => {
    mockApi(base());
    renderApp('/course-settings', { session: sisSession });
    const user = userEvent.setup();
    const select = await screen.findByLabelText('Course');
    await user.selectOptions(select, await within(select).findByRole('option', { name: /CSIS222/ }));

    expect(await screen.findByText(/uses the standard thresholds/)).toBeInTheDocument();
    expect(
      screen.getByText(/absences the student and their instructor/),
    ).toBeInTheDocument();
    expect(screen.getByText(/whether to drop the student/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing is sent to the student at this point/)).toBeInTheDocument();
  });

  it('saves the thresholds the director typed', async () => {
    const { calls } = mockApi(
      base({ 'PUT /api/courses/c-1/automation-config': [200, { ...CONFIG, is_default: false }] }),
    );
    renderApp('/course-settings', { session: sisSession });
    const user = userEvent.setup();
    const select = await screen.findByLabelText('Course');
    await user.selectOptions(select, await within(select).findByRole('option', { name: /CSIS222/ }));

    const warning = await screen.findByLabelText('Warning threshold');
    await user.clear(warning);
    await user.type(warning, '4');
    await user.click(screen.getByRole('button', { name: 'Save' }));

    const put = calls.find((call) => call.method === 'PUT');
    expect(put.body).toEqual({ warning_threshold: 4, drop_threshold: 6, re_ask_interval: 1 });
    expect(await screen.findByRole('status')).toHaveTextContent('Saved.');
  });
});

describe('drop decision prompts', () => {
  it('renders nothing when there is nothing to decide', async () => {
    mockApi(base());
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('heading', { name: /Good (morning|afternoon|evening)/ });
    expect(screen.queryByRole('region', { name: 'Drop decisions' })).not.toBeInTheDocument();
  });

  it('asks the spec question on the dashboard, with both answers', async () => {
    mockApi(base({ 'GET /api/drop-prompts': [200, [PROMPT]] }));
    renderApp('/dashboard', { session: sisSession });

    const region = await screen.findByRole('region', { name: 'Drop decisions' });
    expect(region).toHaveTextContent(
      'Sara Nassar has reached 6 absences in Data Structures. Drop this student from the course?',
    );
    expect(within(region).getByRole('button', { name: /Yes, drop Sara Nassar/ })).toBeInTheDocument();
    expect(within(region).getByRole('button', { name: 'No, keep Sara Nassar' })).toBeInTheDocument();
    expect(region).toHaveTextContent(/removes the student from the course in the SIS first, then here/);
  });

  it('groups a class that crossed the threshold together under its course', async () => {
    const other = { id: 'c-2', course_code: 'CS401', course_name: 'Machine Learning' };
    mockApi(
      base({
        'GET /api/drop-prompts': [
          200,
          [
            PROMPT,
            { ...PROMPT, id: 'p-2', course: other, student_name: 'Lina Aoun', student_number: 'S003' },
            { ...PROMPT, id: 'p-3', student_name: 'Omar Haddad', student_number: 'S002' },
          ],
        ],
      }),
    );
    renderApp('/dashboard', { session: sisSession });

    const region = await screen.findByRole('region', { name: 'Drop decisions' });
    const groups = within(region).getAllByRole('group');
    expect(groups.map((group) => group.getAttribute('aria-label'))).toEqual([
      'Drop decisions for CSIS222',
      'Drop decisions for CS401',
    ]);
    const csis = within(region).getByRole('group', { name: 'Drop decisions for CSIS222' });
    expect(csis).toHaveTextContent('2 students');
    expect(within(csis).getAllByRole('button', { name: /^Yes, drop / })).toHaveLength(2);
    expect(within(region).queryByRole('button', { name: /all/i })).not.toBeInTheDocument();
  });

  it('sends No for the right student when a course has several', async () => {
    const { calls } = mockApi(
      base({
        'GET /api/drop-prompts': [
          200,
          [PROMPT, { ...PROMPT, id: 'p-3', student_name: 'Omar Haddad', student_number: 'S002' }],
        ],
        'POST /api/drop-prompts/p-3/decision': [
          200,
          { prompt: { ...PROMPT, id: 'p-3', status: 'no' }, dropped: false, notifications_queued: 2 },
        ],
      }),
    );
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'No, keep Omar Haddad' }));

    const post = calls.find((call) => call.method === 'POST');
    expect(post.path).toBe('/api/drop-prompts/p-3/decision');
    expect(post.body).toEqual({ decision: 'no' });
  });

  it.each([INSTRUCTOR_ME, DIRECTOR_ME])('requires confirmation for the selected student as $role', async (me) => {
    const other = { ...PROMPT, id: 'p-3', student_name: 'Omar Haddad', student_number: 'S002' };
    let prompts = [PROMPT, other];
    const { calls } = mockApi(
      base({
        'GET /api/me': [200, me],
        'GET /api/drop-prompts': () => [200, prompts],
        'POST /api/drop-prompts/p-3/decision': () => {
          prompts = [PROMPT];
          return [200, { prompt: { ...other, status: 'yes' }, dropped: true, notifications_queued: 0 }];
        },
      }),
    );
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Yes, drop Omar Haddad' }));
    const dialog = screen.getByRole('dialog', { name: 'Drop Student' });
    expect(dialog).toHaveAccessibleDescription(/Are you sure you want to drop this student\? Omar Haddad/);
    expect(within(dialog).getByRole('button', { name: 'No, Cancel' })).toHaveFocus();
    expect(calls.filter((call) => call.method === 'POST')).toHaveLength(0);

    await user.dblClick(within(dialog).getByRole('button', { name: 'Yes, Drop Student' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Yes, drop Omar Haddad' })).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Yes, drop Sara Nassar' })).toBeEnabled();
    expect(calls.filter((call) => call.method === 'POST')).toEqual([
      expect.objectContaining({ path: '/api/drop-prompts/p-3/decision', body: { decision: 'yes' } }),
    ]);
  });

  it.each(['No, Cancel', 'Close', 'Escape'])('dismisses via %s and restores focus without posting a decision', async (dismiss) => {
    const { calls } = mockApi(base({ 'GET /api/drop-prompts': [200, [PROMPT]] }));
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();
    const trigger = await screen.findByRole('button', { name: 'Yes, drop Sara Nassar' });
    await user.click(trigger);
    const dialog = screen.getByRole('dialog', { name: 'Drop Student' });

    if (dismiss === 'Escape') {
      fireEvent(dialog, new Event('cancel', { cancelable: true }));
    } else {
      await user.click(within(dialog).getByRole('button', { name: dismiss }));
    }

    expect(dialog).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
    expect(calls.filter((call) => call.method === 'POST')).toHaveLength(0);
  });

  it('shows a failed decision request and allows another attempt', async () => {
    mockApi(base({
      'GET /api/drop-prompts': [200, [PROMPT]],
      'POST /api/drop-prompts/p-1/decision': [502, { error: { message: 'SIS temporarily unavailable' } }],
    }));
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();
    const trigger = await screen.findByRole('button', { name: 'Yes, drop Sara Nassar' });
    await user.click(trigger);
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Yes, Drop Student' }));

    expect(await screen.findByText('SIS temporarily unavailable')).toBeInTheDocument();
    await waitFor(() => expect(trigger).toBeEnabled());
  });

  it('shows an SIS refusal and says nothing changed in Marsad', async () => {
    mockApi(
      base({
        'GET /api/drop-prompts': [
          200,
          [{ ...PROMPT, status: 'sis_failed', last_error: 'the SIS is unreachable' }],
        ],
      }),
    );
    renderApp('/dashboard', { session: sisSession });

    const region = await screen.findByRole('region', { name: 'Drop decisions' });
    expect(region).toHaveTextContent('The SIS refused the last attempt');
    expect(region).toHaveTextContent(
      'the SIS is unreachable — nothing was changed in Marsad, so you can try again.',
    );
    expect(within(region).getByRole('button', { name: /Yes, drop/ })).toBeEnabled();
  });

  it('is not shown to a student', async () => {
    mockApi(base({ 'GET /api/me': [200, STUDENT_ME], 'GET /api/drop-prompts': [200, [PROMPT]] }));
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('heading', { name: /Good (morning|afternoon|evening)/ });
    expect(screen.queryByRole('region', { name: 'Drop decisions' })).not.toBeInTheDocument();
  });
});

describe('the notifications log', () => {
  it('warns that an unconfigured channel means nothing is delivered', async () => {
    mockApi(base());
    renderApp('/notifications', { session: sisSession });
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('email (SMTP_HOST, SMTP_FROM not set)');
    expect(alert).toHaveTextContent('recorded as failed instead of being sent');
  });

  it('shows failures with their reason, never as sent', async () => {
    mockApi(
      base({
        'GET /api/notifications': [
          200,
          [
            {
              id: 'n-1',
              type: 'absence_warning',
              channel: 'email',
              status: 'failed',
              recipient_type: 'student',
              recipient_address: 'sara@u1.example',
              error: 'email is not configured: SMTP_HOST, SMTP_FROM not set',
              related_student_id: 'st-1',
              related_course_id: 'c-1',
              created_at: '2026-09-21T09:00:00Z',
              sent_at: null,
            },
          ],
        ],
      }),
    );
    renderApp('/notifications', { session: sisSession });

    const table = await screen.findByRole('table', { name: 'Notification attempts' });
    expect(table).toHaveTextContent('Absence warning');
    expect(table).toHaveTextContent('failed');
    expect(table).toHaveTextContent('SMTP_HOST, SMTP_FROM not set');
    expect(table).not.toHaveTextContent('sent');
  });

  it('shows a delivered message as sent', async () => {
    mockApi(
      base({
        'GET /api/notifications/channels': [
          200,
          [
            { name: 'email', configured: true, missing: '' },
            { name: 'whatsapp', configured: true, missing: '' },
          ],
        ],
        'GET /api/notifications': [
          200,
          [
            {
              id: 'n-2',
              type: 'drop_reminder',
              channel: 'whatsapp',
              status: 'sent',
              recipient_type: 'student',
              recipient_address: '+96170123456',
              error: null,
              related_student_id: 'st-1',
              related_course_id: 'c-1',
              created_at: '2026-09-21T09:00:00Z',
              sent_at: '2026-09-21T09:00:05Z',
            },
          ],
        ],
      }),
    );
    renderApp('/notifications', { session: sisSession });

    const table = await screen.findByRole('table', { name: 'Notification attempts' });
    expect(table).toHaveTextContent('Drop reminder');
    expect(table).toHaveTextContent('sent');
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  });
});

describe('retrying a failed notice', () => {
  const READY = [
    200,
    [
      { name: 'email', configured: true, missing: '' },
      { name: 'whatsapp', configured: false, missing: 'TWILIO_ACCOUNT_SID not set' },
    ],
  ];
  const FAILED = {
    id: 'n-3',
    type: 'absence_warning',
    channel: 'email',
    status: 'failed',
    recipient_type: 'student',
    recipient_address: 'sara@u1.example',
    error: 'SMTP refused the message: getaddrinfo failed',
    related_student_id: 'st-1',
    related_course_id: 'c-1',
    created_at: '2026-09-21T09:00:00Z',
    sent_at: null,
    retryable: true,
  };

  it('sends it again and shows what happened', async () => {
    const SENT = { ...FAILED, status: 'sent', error: null, sent_at: '2026-09-21T09:05:00Z', retryable: false };
    let retried = false;
    const { calls } = mockApi(
      base({
        'GET /api/notifications/channels': READY,
        'GET /api/notifications': () => [200, [retried ? SENT : FAILED]],
        'POST /api/notifications/n-3/retry': () => {
          retried = true;
          return [200, SENT];
        },
      }),
    );
    renderApp('/notifications', { session: sisSession });

    await userEvent.click(
      await screen.findByRole('button', { name: 'Retry Absence warning by email to sara@u1.example' }),
    );

    expect(await screen.findByRole('status')).toHaveTextContent('Sent again to sara@u1.example.');
    const table = screen.getByRole('table', { name: 'Notification attempts' });
    await waitFor(() => expect(table).toHaveTextContent('sent'));
    expect(within(table).queryByRole('button', { name: /Retry/ })).not.toBeInTheDocument();
    expect(calls.filter((call) => call.method === 'POST').map((call) => call.path)).toEqual([
      '/api/notifications/n-3/retry',
    ]);
  });

  it('says so when the retry fails again', async () => {
    const STILL = { ...FAILED, error: 'SMTP refused the message: mailbox unavailable' };
    mockApi(
      base({
        'GET /api/notifications/channels': READY,
        'GET /api/notifications': [200, [FAILED]],
        'POST /api/notifications/n-3/retry': [200, STILL],
      }),
    );
    renderApp('/notifications', { session: sisSession });

    await userEvent.click(await screen.findByRole('button', { name: /^Retry Absence warning/ }));

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Still not delivered: SMTP refused the message: mailbox unavailable',
    );
  });

  it('shows why a retry was refused', async () => {
    mockApi(
      base({
        'GET /api/notifications/channels': READY,
        'GET /api/notifications': [200, [FAILED]],
        'POST /api/notifications/n-3/retry': [
          409,
          {
            error: {
              code: 'no_address',
              message: 'There is no email address on file for this recipient. Add it in the SIS, then retry.',
            },
          },
        ],
      }),
    );
    renderApp('/notifications', { session: sisSession });

    await userEvent.click(await screen.findByRole('button', { name: /^Retry Absence warning/ }));

    expect(await screen.findByText(/no email address on file for this recipient/)).toBeInTheDocument();
  });

  it('is not offered when it could not deliver or could not repeat the message', async () => {
    mockApi(
      base({
        'GET /api/notifications/channels': READY,
        'GET /api/notifications': [
          200,
          [
            { ...FAILED, id: 'n-4', channel: 'whatsapp', recipient_address: '+96170000001' },
            { ...FAILED, id: 'n-5', retryable: false },
            { ...FAILED, id: 'n-6', status: 'sent', error: null, retryable: false },
          ],
        ],
      }),
    );
    renderApp('/notifications', { session: sisSession });

    const table = await screen.findByRole('table', { name: 'Notification attempts' });
    expect(within(table).getAllByRole('row')).toHaveLength(4);
    expect(within(table).queryByRole('button', { name: /Retry/ })).not.toBeInTheDocument();
  });
});
