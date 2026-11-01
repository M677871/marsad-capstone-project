import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { BRANDING, DIRECTOR_ME, renderApp, sisSession } from '../../../test/utils.jsx';

// The enrollment screen's search box and filters (GET /api/students?q=…), and the questions the
// API asks when a face already belongs to another student (409 duplicate_face /
// possible_duplicate_face).

const row = (id, name, number, photos = 0) => ({
  student: { id, sis_student_id: id.toUpperCase(), name, student_number: number, email: `${id}@u.example` },
  photo_count: photos,
  model_version: photos ? 'c'.repeat(64) : null,
  matches_current_model: photos > 0,
});

const SARA = row('st-1', 'Sara Nassar', 'S001');
const OMAR = row('st-2', 'Omar Haddad', 'S002', 3);
const OLA = row('st-3', 'Ola Odeh', 'S003');
const ALL = { current_model_version: 'c'.repeat(64), stale_students: 0, total: 3, students: [OLA, OMAR, SARA] };

const SECTIONS = [
  {
    id: 'sec-1',
    sis_section_id: 'S1',
    section_name: 'A',
    room: 'B201',
    course: { id: 'c-1', sis_course_id: 'C1', course_code: 'CSIS222', course_name: 'DS' },
    semester: { id: 'sem-1', name: 'Fall 2026' },
    instructor: null,
  },
];

/**
 * A fetch mock that records each request's abort signal, and answers searches through
 * `searches(url, signal)`, which may hold a request open to see whether it gets aborted.
 */
function mockServer({ searches, routes = {} }) {
  const calls = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
    const url = new URL(input);
    const method = init.method ?? 'GET';
    calls.push({ method, path: url.pathname, params: url.searchParams, signal: init.signal, form: init.body });
    const json = (status, body) =>
      new Response(status === 204 ? null : JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
      });
    if (method === 'GET' && url.pathname === '/api/students' && url.search) {
      return searches(url, init.signal, json);
    }
    const handler = {
      'GET /api/me': [200, DIRECTOR_ME],
      'GET /api/branding': [200, BRANDING],
      'GET /api/students': [200, ALL],
      'GET /api/sections': [200, SECTIONS],
      ...routes,
    }[`${method} ${url.pathname}`];
    if (!handler) return json(404, { error: { code: 'not_found', message: 'no mock' } });
    const [status, body] = typeof handler === 'function' ? handler({ url, form: init.body }) : handler;
    return json(status, body);
  });
  return calls;
}

const page = (students, total = students.length) => ({
  current_model_version: 'c'.repeat(64),
  stale_students: 0,
  total,
  students,
});

const searchCalls = (calls) => calls.filter((c) => c.path === '/api/students' && [...c.params].length);

function open() {
  renderApp('/enrollment', { session: sisSession });
  return userEvent.setup();
}

afterEach(() => vi.restoreAllMocks());

describe('the student search', () => {
  it('waits for the typing to stop, then searches once', async () => {
    const calls = mockServer({ searches: (url, _signal, json) => json(200, page([SARA])) });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });

    await user.type(screen.getByRole('searchbox', { name: 'Search students' }), 'sara');
    await screen.findByText('1 student match “sara”.');

    const made = searchCalls(calls);
    expect(made).toHaveLength(1);
    expect(made[0].params.get('q')).toBe('sara');
    expect(made[0].params.get('limit')).toBe('50');
    const select = screen.getByRole('combobox', { name: 'Student' });
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Select a student…',
      'Sara Nassar — S001',
    ]);
  });

  it('abandons a search that is overtaken by more typing', async () => {
    const calls = mockServer({
      searches: (url, signal, json) =>
        url.searchParams.get('q') === 'om'
          ? new Promise((_resolve, reject) =>
              signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError'))),
            )
          : json(200, page([OMAR])),
    });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    const box = screen.getByRole('searchbox', { name: 'Search students' });

    await user.type(box, 'om');
    await waitFor(() => expect(searchCalls(calls)).toHaveLength(1));
    await user.type(box, 'ar');
    await screen.findByText('1 student match “omar”.');

    const [stale, fresh] = searchCalls(calls);
    expect(stale.params.get('q')).toBe('om');
    expect(stale.signal.aborted).toBe(true);
    expect(fresh.params.get('q')).toBe('omar');
  });

  it('clears with the × button or Escape, back to the whole list', async () => {
    mockServer({ searches: (url, _signal, json) => json(200, page([SARA])) });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    const box = screen.getByRole('searchbox', { name: 'Search students' });

    await user.type(box, 'sara');
    await screen.findByText('1 student match “sara”.');
    await user.click(screen.getByRole('button', { name: 'Clear search' }));
    expect(box).toHaveValue('');
    expect(screen.queryByRole('button', { name: 'Clear search' })).toBeNull();
    const select = screen.getByRole('combobox', { name: 'Student' });
    expect(within(select).getAllByRole('option')).toHaveLength(4); // the prompt and all three

    await user.type(box, 'sara{Escape}');
    expect(box).toHaveValue('');
  });

  it('says so when nothing matches', async () => {
    mockServer({ searches: (url, _signal, json) => json(200, page([])) });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await user.type(screen.getByRole('searchbox', { name: 'Search students' }), 'zzz');
    expect(await screen.findByText('No students match “zzz”.')).toBeInTheDocument();
  });

  it('counts the matches and fetches the next page on request', async () => {
    const calls = mockServer({
      searches: (url, _signal, json) =>
        url.searchParams.get('offset') === '2' ? json(200, page([SARA], 3)) : json(200, page([OLA, OMAR], 3)),
    });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await user.type(screen.getByRole('searchbox', { name: 'Search students' }), 'a');
    await screen.findByText('3 students match “a” — showing 2.');

    await user.click(screen.getByRole('button', { name: 'Show more' }));
    await screen.findByText('3 students match “a”.');
    expect(searchCalls(calls).map((c) => c.params.get('offset'))).toEqual([null, '2']);
    expect(screen.queryByRole('button', { name: 'Show more' })).toBeNull();
  });

  it('filters by enrollment state and by a section loaded only when asked for', async () => {
    const calls = mockServer({ searches: (url, _signal, json) => json(200, page([SARA])) });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    expect(calls.some((c) => c.path === '/api/sections')).toBe(false);

    await user.selectOptions(screen.getByRole('combobox', { name: 'Enrollment status' }), 'not_enrolled');
    await waitFor(() => expect(searchCalls(calls)).toHaveLength(1));
    expect(searchCalls(calls)[0].params.get('enrollment')).toBe('not_enrolled');
    expect(searchCalls(calls)[0].params.get('q')).toBeNull();

    const section = screen.getByRole('combobox', { name: 'Section' });
    await user.click(section);
    await within(section).findByRole('option', { name: 'CSIS222 A' });
    await user.selectOptions(section, 'sec-1');
    await waitFor(() => expect(searchCalls(calls).at(-1).params.get('section_id')).toBe('sec-1'));
    expect(searchCalls(calls).at(-1).params.get('enrollment')).toBe('not_enrolled');
  });

  it('keeps the chosen student while the search changes', async () => {
    mockServer({
      searches: (url, _signal, json) =>
        json(200, page(url.searchParams.get('q') === 'sara' ? [SARA] : [OMAR])),
    });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    const box = screen.getByRole('searchbox', { name: 'Search students' });
    await user.type(box, 'sara');
    await screen.findByText('1 student match “sara”.');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Student' }), 'st-1');
    expect(await screen.findByRole('button', { name: /Enroll Sara Nassar/ })).toBeInTheDocument();

    await user.clear(box);
    await user.type(box, 'omar');
    await screen.findByText('1 student match “omar”.');
    // Still Sara's panel, and Sara still listed — after the results — so the picker says who is
    // chosen.
    expect(screen.getByRole('button', { name: /Enroll Sara Nassar/ })).toBeInTheDocument();
    const select = screen.getByRole('combobox', { name: 'Student' });
    expect(select).toHaveValue('st-1');
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Select a student…',
      'Omar Haddad — S002 (enrolled: 3 photos)',
      'Sara Nassar — S001',
    ]);
  });
});

// -- duplicate questions --------------------------------------------------------------------

const jpeg = (name) => new File([new Uint8Array([1, 2, 3])], name, { type: 'image/jpeg' });

function refusal(code, tier, extra = {}) {
  return {
    error: {
      code,
      message: `refused: ${tier}`,
      details: {
        tier,
        matches: [
          {
            student_id: 'st-2',
            name: 'Omar Haddad',
            student_number: 'S002',
            similarity: tier === 'possible_match' ? 0.42 : tier === 'same_photo' ? 1 : 0.8,
            tier,
            same_file: tier === 'same_photo',
            photos: [0, 1, 2],
          },
        ],
        hidden_matches: 0,
        can_confirm_distinct: tier === 'likely_same_person',
        can_confirm_possible_match: tier === 'possible_match',
        ...extra,
      },
    },
  };
}

/** Sara's enrollment answered first with `first`, then with 201. Returns every POST's form. */
function enrollmentServer(first) {
  const forms = [];
  mockServer({
    searches: (url, _signal, json) => json(200, page([SARA])),
    routes: {
      'POST /api/students/st-1/face-enrollment': ({ form }) => {
        forms.push(form);
        if (forms.length === 1) return [409, first];
        return [201, { student_id: 'st-1', photos_accepted: 3, model_version: 'c'.repeat(64), consistency: 0.97 }];
      },
    },
  });
  return forms;
}

async function tryToEnrollSara(user) {
  await user.selectOptions(await screen.findByRole('combobox', { name: 'Student' }), 'st-1');
  await user.upload(screen.getByLabelText('Use existing photos'), [jpeg('1.jpg'), jpeg('2.jpg'), jpeg('3.jpg')]);
  await user.click(screen.getByRole('button', { name: /Enroll Sara Nassar/ }));
}

describe('a face that is already enrolled', () => {
  it('the same photo: only a different photo will do', async () => {
    const forms = enrollmentServer(refusal('duplicate_face', 'same_photo'));
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await tryToEnrollSara(user);

    const notice = await screen.findByRole('alert');
    expect(within(notice).getByText('This photo is already enrolled for another student')).toBeInTheDocument();
    expect(within(notice).getByText('Omar Haddad')).toBeInTheDocument();
    expect(within(notice).getByText(/the very same photo file/)).toBeInTheDocument();
    expect(within(notice).getAllByRole('button').map((b) => b.textContent)).toEqual(['Use a different photo']);

    await user.click(within(notice).getByRole('button', { name: 'Use a different photo' }));
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryAllByRole('img', { name: /Capture/ })).toHaveLength(0);
    expect(forms).toHaveLength(1);
  });

  it('likely the same person: twins are confirmed with a written reason', async () => {
    const forms = enrollmentServer(refusal('duplicate_face', 'likely_same_person'));
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await tryToEnrollSara(user);

    const notice = await screen.findByRole('alert');
    expect(within(notice).getByText(/similarity 0\.80/)).toBeInTheDocument();
    await user.click(within(notice).getByRole('button', { name: 'These are different people (e.g. twins)' }));
    const confirm = within(notice).getByRole('button', { name: 'Confirm and enroll' });
    expect(confirm).toBeDisabled();

    await user.type(within(notice).getByLabelText(/Why are they different people/), 'Twins; ID cards checked.');
    await user.click(confirm);
    await screen.findByText(/Enrolled from 3 photos/);

    const second = forms[1];
    expect(second.getAll('photos')).toHaveLength(3);
    expect(second.getAll('confirm_distinct_from')).toEqual(['st-2']);
    expect(second.get('distinct_reason')).toBe('Twins; ID cards checked.');
    expect(second.get('confirm_possible_match')).toBeNull();
  });

  it('a possible match: a simple confirmation', async () => {
    const forms = enrollmentServer(refusal('possible_duplicate_face', 'possible_match'));
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await tryToEnrollSara(user);

    const notice = await screen.findByRole('alert');
    expect(within(notice).queryByRole('button', { name: /different people/ })).toBeNull();
    await user.click(within(notice).getByRole('button', { name: 'This is a different person — enroll' }));
    await screen.findByText(/Enrolled from 3 photos/);
    expect(forms[1].get('confirm_possible_match')).toBe('true');
    expect(forms[1].getAll('confirm_distinct_from')).toEqual([]);
  });

  it('a possible match can be cancelled', async () => {
    enrollmentServer(refusal('possible_duplicate_face', 'possible_match'));
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await tryToEnrollSara(user);
    await user.click(within(await screen.findByRole('alert')).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('a student the director may not see is not named', async () => {
    enrollmentServer(
      refusal('duplicate_face', 'likely_same_person', {
        matches: [],
        hidden_matches: 1,
        can_confirm_distinct: false,
      }),
    );
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await tryToEnrollSara(user);
    const notice = await screen.findByRole('alert');
    expect(within(notice).queryByText('Omar Haddad')).toBeNull();
    expect(within(notice).getByText(/not one you can see/)).toBeInTheDocument();
    expect(within(notice).queryByRole('button', { name: /different people/ })).toBeNull();
  });

  it('an ordinary enrollment sends nothing but the photos', async () => {
    const forms = [];
    mockServer({
      searches: (url, _signal, json) => json(200, page([SARA])),
      routes: {
        'POST /api/students/st-1/face-enrollment': ({ form }) => {
          forms.push(form);
          return [201, { student_id: 'st-1', photos_accepted: 3, model_version: 'c'.repeat(64), consistency: 0.97 }];
        },
      },
    });
    const user = open();
    await screen.findByRole('option', { name: /Sara Nassar/ });
    await tryToEnrollSara(user);
    await screen.findByText(/Enrolled from 3 photos/);
    expect([...forms[0].keys()]).toEqual(['photos', 'photos', 'photos']);
  });
});
