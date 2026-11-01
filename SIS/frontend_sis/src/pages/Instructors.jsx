import { useState } from 'react';

import { useAuth } from '../auth/context.js';
import { ErrorMessage } from '../components/ErrorMessage.jsx';
import { useLoad } from '../components/useLoad.js';

const blankToNull = (value) => (value.trim() === '' ? null : value.trim());

export default function Instructors() {
  const { request, universityId } = useAuth();
  const instructors = useLoad(
    () => request(`/universities/${universityId}/instructors`),
    `instructors:${universityId}`,
  );
  const [editingId, setEditingId] = useState(null);
  const [assignmentsFor, setAssignmentsFor] = useState(null);

  return (
    <>
      <h1>Instructors</h1>
      <ErrorMessage error={instructors.error} />
      {instructors.loading && <p>Loading…</p>}
      {instructors.data && (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Phone</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {instructors.data.map((instructor) =>
              editingId === instructor.id ? (
                <tr key={instructor.id}>
                  <td colSpan={4}>
                    <EditInstructorForm
                      instructor={instructor}
                      onDone={() => {
                        setEditingId(null);
                        instructors.reload();
                      }}
                      onCancel={() => setEditingId(null)}
                    />
                  </td>
                </tr>
              ) : (
                <tr key={instructor.id}>
                  <td>{instructor.name}</td>
                  <td>{instructor.email}</td>
                  <td>{instructor.phone ?? '—'}</td>
                  <td>
                    <button type="button" onClick={() => setEditingId(instructor.id)}>
                      Edit
                    </button>{' '}
                    <button
                      type="button"
                      aria-pressed={assignmentsFor?.id === instructor.id}
                      onClick={() =>
                        setAssignmentsFor(assignmentsFor?.id === instructor.id ? null : instructor)
                      }
                    >
                      Assigned sections
                    </button>
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      )}
      {assignmentsFor && <AssignedSections instructor={assignmentsFor} />}
      <NewInstructorForm universityId={universityId} onCreated={instructors.reload} />
    </>
  );
}

function AssignedSections({ instructor }) {
  const { request } = useAuth();
  const sections = useLoad(
    () => request(`/instructors/${instructor.id}/assigned-sections`),
    `assigned:${instructor.id}`,
  );
  return (
    <section aria-label={`Sections assigned to ${instructor.name}`}>
      <h2>Sections assigned to {instructor.name}</h2>
      <p>Assignments are set on the Sections page.</p>
      <ErrorMessage error={sections.error} />
      {sections.data?.length === 0 && <p>No assigned sections.</p>}
      {sections.data?.length > 0 && (
        <ul>
          {sections.data.map((s) => (
            <li key={s.id}>
              {s.course_code}-{s.section_name} ({s.course_name}), {s.semester_name}
              {s.room ? `, room ${s.room}` : ''}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function NewInstructorForm({ universityId, onCreated }) {
  const { request } = useAuth();
  const empty = { name: '', email: '', password: '', phone: '' };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState(null);
  const field = (name) => ({
    value: form[name],
    onChange: (e) => setForm({ ...form, [name]: e.target.value }),
  });

  async function create(event) {
    event.preventDefault();
    setError(null);
    try {
      await request(`/universities/${universityId}/instructors`, {
        method: 'POST',
        body: { ...form, phone: blankToNull(form.phone) },
      });
      setForm(empty);
      onCreated();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <form onSubmit={create} aria-label="New instructor">
      <fieldset>
        <legend>New instructor</legend>
        <label>
          Name <input required {...field('name')} />
        </label>
        <label>
          Email <input type="email" required {...field('email')} />
        </label>
        <label>
          Initial password{' '}
          <input type="password" autoComplete="new-password" required minLength={8} {...field('password')} />
        </label>
        <label>
          Phone (E.164, optional) <input placeholder="+96170123456" {...field('phone')} />
        </label>
        <ErrorMessage error={error} />
        <button type="submit">Add instructor</button>
      </fieldset>
    </form>
  );
}

function EditInstructorForm({ instructor, onDone, onCancel }) {
  const { request } = useAuth();
  const [form, setForm] = useState({
    name: instructor.name,
    email: instructor.email,
    phone: instructor.phone ?? '',
    password: '',
  });
  const [error, setError] = useState(null);
  const field = (name) => ({
    value: form[name],
    onChange: (e) => setForm({ ...form, [name]: e.target.value }),
  });

  async function save(event) {
    event.preventDefault();
    setError(null);
    const { password, ...rest } = form;
    const body = { ...rest, phone: blankToNull(form.phone) };
    if (password !== '') body.password = password;
    try {
      await request(`/instructors/${instructor.id}`, { method: 'PATCH', body });
      onDone();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <form onSubmit={save} aria-label={`Edit ${instructor.name}`}>
      <label>
        Name <input required {...field('name')} />
      </label>
      <label>
        Email <input type="email" required {...field('email')} />
      </label>
      <label>
        Phone <input {...field('phone')} />
      </label>
      <label>
        New password (leave blank to keep){' '}
        <input type="password" autoComplete="new-password" minLength={8} {...field('password')} />
      </label>
      <ErrorMessage error={error} />
      <button type="submit">Save</button>{' '}
      <button type="button" onClick={onCancel}>
        Cancel
      </button>
    </form>
  );
}
