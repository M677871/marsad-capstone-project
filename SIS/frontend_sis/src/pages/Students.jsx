import { useState } from 'react';

import { useAuth } from '../auth/context.js';
import { ErrorMessage } from '../components/ErrorMessage.jsx';
import { useLoad } from '../components/useLoad.js';

const blankToNull = (value) => (value.trim() === '' ? null : value.trim());

export default function Students() {
  const { request, universityId } = useAuth();
  const students = useLoad(
    () => request(`/universities/${universityId}/students`),
    `students:${universityId}`,
  );
  const [editingId, setEditingId] = useState(null);

  return (
    <>
      <h1>Students</h1>
      <p>Students are deactivated rather than deleted, so their history is kept.</p>
      <ErrorMessage error={students.error} />
      {students.loading && <p>Loading…</p>}
      {students.data && (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Student number</th>
              <th>Email</th>
              <th>Phone</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {students.data.map((student) =>
              editingId === student.id ? (
                <tr key={student.id}>
                  <td colSpan={6}>
                    <EditStudentForm
                      student={student}
                      onDone={() => {
                        setEditingId(null);
                        students.reload();
                      }}
                      onCancel={() => setEditingId(null)}
                    />
                  </td>
                </tr>
              ) : (
                <tr key={student.id}>
                  <td>{student.name}</td>
                  <td>{student.student_number}</td>
                  <td>{student.email}</td>
                  <td>{student.phone ?? '—'}</td>
                  <td>{student.status}</td>
                  <td>
                    <button type="button" onClick={() => setEditingId(student.id)}>
                      Edit
                    </button>
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      )}
      <NewStudentForm universityId={universityId} onCreated={students.reload} />
    </>
  );
}

function NewStudentForm({ universityId, onCreated }) {
  const { request } = useAuth();
  const empty = { name: '', student_number: '', email: '', password: '', phone: '', status: 'active' };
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
      await request(`/universities/${universityId}/students`, {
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
    <form onSubmit={create} aria-label="New student">
      <fieldset>
        <legend>New student</legend>
        <label>
          Name <input required {...field('name')} />
        </label>
        <label>
          Student number <input required {...field('student_number')} />
        </label>
        <label>
          Email <input type="email" required {...field('email')} />
        </label>
        <label>
          Initial password <input type="password" autoComplete="new-password" required minLength={8} {...field('password')} />
        </label>
        <label>
          Phone (E.164, optional) <input placeholder="+96170123456" {...field('phone')} />
        </label>
        <label>
          Status
          <select {...field('status')}>
            <option value="active">active</option>
            <option value="inactive">inactive</option>
          </select>
        </label>
        <ErrorMessage error={error} />
        <button type="submit">Add student</button>
      </fieldset>
    </form>
  );
}

function EditStudentForm({ student, onDone, onCancel }) {
  const { request } = useAuth();
  const [form, setForm] = useState({
    name: student.name,
    student_number: student.student_number,
    email: student.email,
    phone: student.phone ?? '',
    status: student.status,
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
      await request(`/students/${student.id}`, { method: 'PATCH', body });
      onDone();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <form onSubmit={save} aria-label={`Edit ${student.name}`}>
      <label>
        Name <input required {...field('name')} />
      </label>
      <label>
        Student number <input required {...field('student_number')} />
      </label>
      <label>
        Email <input type="email" required {...field('email')} />
      </label>
      <label>
        Phone <input {...field('phone')} />
      </label>
      <label>
        Status
        <select {...field('status')}>
          <option value="active">active</option>
          <option value="inactive">inactive</option>
        </select>
      </label>
      <label>
        New password (leave blank to keep) <input type="password" autoComplete="new-password" minLength={8} {...field('password')} />
      </label>
      <ErrorMessage error={error} />
      <button type="submit">Save</button>{' '}
      <button type="button" onClick={onCancel}>
        Cancel
      </button>
    </form>
  );
}
