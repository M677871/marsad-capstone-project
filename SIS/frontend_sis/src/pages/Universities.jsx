import { useState } from 'react';

import { useAuth } from '../auth/context.js';
import { ErrorMessage } from '../components/ErrorMessage.jsx';
import { useLoad } from '../components/useLoad.js';

// A director manages exactly one university: its name/logo (which Marsad renders in its header)
// and its semesters (which sections belong to).
export default function Universities() {
  const { request, universityId } = useAuth();
  const university = useLoad(
    () => request(`/universities/${universityId}`),
    `university:${universityId}`,
  );
  const semesters = useLoad(
    () => request(`/semesters?university_id=${encodeURIComponent(universityId)}`),
    `semesters:${universityId}`,
  );

  return (
    <>
      <h1>University</h1>
      <ErrorMessage error={university.error} />
      {university.data && (
        <UniversityForm
          key={`${university.data.name}|${university.data.logo_url}`}
          university={university.data}
          onSaved={university.reload}
        />
      )}

      <h2>Semesters</h2>
      <ErrorMessage error={semesters.error} />
      {semesters.data && (
        <SemesterTable semesters={semesters.data} onChanged={semesters.reload} />
      )}
      <NewSemesterForm universityId={universityId} onCreated={semesters.reload} />
    </>
  );
}

function UniversityForm({ university, onSaved }) {
  const { request } = useAuth();
  const [name, setName] = useState(university.name);
  const [logoUrl, setLogoUrl] = useState(university.logo_url ?? '');
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);

  async function save(event) {
    event.preventDefault();
    setError(null);
    setSaved(false);
    try {
      await request(`/universities/${university.id}`, {
        method: 'PATCH',
        body: { name, logo_url: logoUrl.trim() === '' ? null : logoUrl.trim() },
      });
      setSaved(true);
      onSaved();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <form onSubmit={save} aria-label="University details">
      <label>
        Name
        <input required value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label>
        Logo URL
        <input type="url" value={logoUrl} onChange={(e) => setLogoUrl(e.target.value)} />
      </label>
      {university.logo_url && (
        <p>
          Current logo: <img src={university.logo_url} alt={`${university.name} logo`} height="40" />
        </p>
      )}
      <ErrorMessage error={error} />
      {saved && <p role="status">Saved.</p>}
      <button type="submit">Save university</button>
    </form>
  );
}

function SemesterTable({ semesters, onChanged }) {
  const [editingId, setEditingId] = useState(null);
  if (semesters.length === 0) return <p>No semesters yet.</p>;
  return (
    <table>
      <thead>
        <tr>
          <th>Name</th>
          <th>Start</th>
          <th>End</th>
          <th />
        </tr>
      </thead>
      <tbody>
        {semesters.map((semester) =>
          editingId === semester.id ? (
            <EditSemesterRow
              key={semester.id}
              semester={semester}
              onDone={() => {
                setEditingId(null);
                onChanged();
              }}
              onCancel={() => setEditingId(null)}
            />
          ) : (
            <tr key={semester.id}>
              <td>{semester.name}</td>
              <td>{semester.start_date}</td>
              <td>{semester.end_date}</td>
              <td>
                <button type="button" onClick={() => setEditingId(semester.id)}>
                  Edit
                </button>
              </td>
            </tr>
          ),
        )}
      </tbody>
    </table>
  );
}

function EditSemesterRow({ semester, onDone, onCancel }) {
  const { request } = useAuth();
  const [form, setForm] = useState({
    name: semester.name,
    start_date: semester.start_date,
    end_date: semester.end_date,
  });
  const [error, setError] = useState(null);

  async function save() {
    setError(null);
    try {
      await request(`/semesters/${semester.id}`, { method: 'PATCH', body: form });
      onDone();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <tr>
      <td>
        <input
          aria-label="Semester name"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
      </td>
      <td>
        <input
          aria-label="Start date"
          type="date"
          value={form.start_date}
          onChange={(e) => setForm({ ...form, start_date: e.target.value })}
        />
      </td>
      <td>
        <input
          aria-label="End date"
          type="date"
          value={form.end_date}
          onChange={(e) => setForm({ ...form, end_date: e.target.value })}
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

function NewSemesterForm({ universityId, onCreated }) {
  const { request } = useAuth();
  const empty = { name: '', start_date: '', end_date: '' };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState(null);

  async function create(event) {
    event.preventDefault();
    setError(null);
    try {
      await request('/semesters', {
        method: 'POST',
        body: { university_id: universityId, ...form },
      });
      setForm(empty);
      onCreated();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <form onSubmit={create} aria-label="New semester">
      <fieldset>
        <legend>New semester</legend>
        <label>
          Name
          <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </label>
        <label>
          Start date
          <input
            type="date"
            required
            value={form.start_date}
            onChange={(e) => setForm({ ...form, start_date: e.target.value })}
          />
        </label>
        <label>
          End date
          <input
            type="date"
            required
            value={form.end_date}
            onChange={(e) => setForm({ ...form, end_date: e.target.value })}
          />
        </label>
        <ErrorMessage error={error} />
        <button type="submit">Add semester</button>
      </fieldset>
    </form>
  );
}
