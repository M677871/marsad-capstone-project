import { useState } from 'react';
import { Link } from 'react-router';

import { useAuth } from '../auth/context.js';
import { ErrorMessage } from '../components/ErrorMessage.jsx';
import { useLoad } from '../components/useLoad.js';

export default function Courses() {
  const { request, universityId } = useAuth();
  const courses = useLoad(
    () => request(`/universities/${universityId}/courses`),
    `courses:${universityId}`,
  );
  const [editingId, setEditingId] = useState(null);
  const [actionError, setActionError] = useState(null);

  async function remove(course) {
    if (!window.confirm(`Delete course ${course.course_code}?`)) return;
    setActionError(null);
    try {
      await request(`/courses/${course.id}`, { method: 'DELETE' });
      courses.reload();
    } catch (caught) {
      setActionError(caught);
    }
  }

  return (
    <>
      <h1>Courses</h1>
      <ErrorMessage error={courses.error} />
      <ErrorMessage error={actionError} />
      {courses.loading && <p>Loading…</p>}
      {courses.data && (
        <table>
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {courses.data.map((course) =>
              editingId === course.id ? (
                <EditCourseRow
                  key={course.id}
                  course={course}
                  onDone={() => {
                    setEditingId(null);
                    courses.reload();
                  }}
                  onCancel={() => setEditingId(null)}
                />
              ) : (
                <tr key={course.id}>
                  <td>{course.course_code}</td>
                  <td>{course.course_name}</td>
                  <td>
                    <Link to={`/sections?course=${course.id}`}>Sections</Link>{' '}
                    <button type="button" onClick={() => setEditingId(course.id)}>
                      Edit
                    </button>{' '}
                    <button type="button" onClick={() => remove(course)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      )}
      <NewCourseForm universityId={universityId} onCreated={courses.reload} />
    </>
  );
}

function EditCourseRow({ course, onDone, onCancel }) {
  const { request } = useAuth();
  const [form, setForm] = useState({
    course_code: course.course_code,
    course_name: course.course_name,
  });
  const [error, setError] = useState(null);

  async function save() {
    setError(null);
    try {
      await request(`/courses/${course.id}`, { method: 'PATCH', body: form });
      onDone();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <tr>
      <td>
        <input
          aria-label="Course code"
          value={form.course_code}
          onChange={(e) => setForm({ ...form, course_code: e.target.value })}
        />
      </td>
      <td>
        <input
          aria-label="Course name"
          value={form.course_name}
          onChange={(e) => setForm({ ...form, course_name: e.target.value })}
        />
      </td>
      <td>
        <button type="button" onClick={save}>
          Save
        </button>{' '}
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
        <ErrorMessage error={error} />
      </td>
    </tr>
  );
}

function NewCourseForm({ universityId, onCreated }) {
  const { request } = useAuth();
  const [form, setForm] = useState({ course_code: '', course_name: '' });
  const [error, setError] = useState(null);

  async function create(event) {
    event.preventDefault();
    setError(null);
    try {
      await request(`/universities/${universityId}/courses`, { method: 'POST', body: form });
      setForm({ course_code: '', course_name: '' });
      onCreated();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <form onSubmit={create} aria-label="New course">
      <fieldset>
        <legend>New course</legend>
        <label>
          Course code{' '}
          <input
            required
            value={form.course_code}
            onChange={(e) => setForm({ ...form, course_code: e.target.value })}
          />
        </label>
        <label>
          Course name{' '}
          <input
            required
            value={form.course_name}
            onChange={(e) => setForm({ ...form, course_name: e.target.value })}
          />
        </label>
        <ErrorMessage error={error} />
        <button type="submit">Add course</button>
      </fieldset>
    </form>
  );
}
