import { useRef, useState } from 'react';
import { useSearchParams } from 'react-router';

import { useAuth } from '../auth/context.js';
import { ConfirmDropDialog } from '../components/ConfirmDropDialog.jsx';
import { ErrorMessage } from '../components/ErrorMessage.jsx';
import { useLoad } from '../components/useLoad.js';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const blankToNull = (value) => (value.trim() === '' ? null : value.trim());
const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—');

export default function Sections() {
  const { request, universityId } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const courseId = searchParams.get('course') ?? '';
  const semesterFilter = searchParams.get('semester') ?? '';
  const sectionId = searchParams.get('section') ?? '';

  const reference = useLoad(async () => {
    const [courses, semesters, instructors, students] = await Promise.all([
      request(`/universities/${universityId}/courses`),
      request(`/semesters?university_id=${encodeURIComponent(universityId)}`),
      request(`/universities/${universityId}/instructors`),
      request(`/universities/${universityId}/students`),
    ]);
    return { courses, semesters, instructors, students };
  }, `reference:${universityId}`);

  const sections = useLoad(
    () =>
      request(
        `/courses/${courseId}/sections${semesterFilter ? `?semester_id=${encodeURIComponent(semesterFilter)}` : ''}`,
      ),
    courseId ? `sections:${courseId}:${semesterFilter}` : null,
  );

  function updateParams(changes) {
    const next = new URLSearchParams(searchParams);
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    setSearchParams(next);
  }

  const ref = reference.data;
  const course = ref?.courses.find((c) => c.id === courseId);
  const selectedSection = sections.data?.find((s) => s.id === sectionId);

  return (
    <>
      <h1>Sections</h1>
      <ErrorMessage error={reference.error} />
      {reference.loading && <p>Loading…</p>}
      {ref && (
        <>
          <div className="filters">
            <label>
              Course
              <select
                value={courseId}
                onChange={(e) => updateParams({ course: e.target.value, section: '' })}
              >
                <option value="">Choose a course…</option>
                {ref.courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.course_code} — {c.course_name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Semester
              <select
                value={semesterFilter}
                onChange={(e) => updateParams({ semester: e.target.value, section: '' })}
              >
                <option value="">All semesters</option>
                {ref.semesters.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {ref.courses.length === 0 && <p>Create a course first.</p>}

          {course && (
            <>
              <h2>
                {course.course_code} sections
              </h2>
              <ErrorMessage error={sections.error} />
              {sections.data && (
                <SectionTable
                  sections={sections.data}
                  reference={ref}
                  selectedId={sectionId}
                  onSelect={(id) => updateParams({ section: id })}
                  onChanged={sections.reload}
                  onDeleted={() => {
                    updateParams({ section: '' });
                    sections.reload();
                  }}
                />
              )}
              <NewSectionForm
                course={course}
                semesters={ref.semesters}
                instructors={ref.instructors}
                onCreated={(created) => {
                  sections.reload();
                  updateParams({ section: created.id });
                }}
              />
            </>
          )}

          {course && selectedSection && (
            <SectionDetail
              key={selectedSection.id}
              course={course}
              section={selectedSection}
              students={ref.students}
            />
          )}
        </>
      )}
    </>
  );
}

function SectionTable({ sections, reference, selectedId, onSelect, onChanged, onDeleted }) {
  const { request } = useAuth();
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState(null);
  const semesterName = (id) => reference.semesters.find((s) => s.id === id)?.name ?? '—';
  const instructorName = (id) => reference.instructors.find((i) => i.id === id)?.name ?? '—';

  async function remove(section) {
    if (!window.confirm(`Delete section ${section.section_name}?`)) return;
    setError(null);
    try {
      await request(`/sections/${section.id}`, { method: 'DELETE' });
      onDeleted();
    } catch (caught) {
      setError(caught);
    }
  }

  if (sections.length === 0) return <p>No sections for this course yet.</p>;
  return (
    <>
      <ErrorMessage error={error} />
      <table>
        <thead>
          <tr>
            <th>Section</th>
            <th>Semester</th>
            <th>Instructor</th>
            <th>Room</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {sections.map((section) =>
            editingId === section.id ? (
              <EditSectionRow
                key={section.id}
                section={section}
                reference={reference}
                onDone={() => {
                  setEditingId(null);
                  onChanged();
                }}
                onCancel={() => setEditingId(null)}
              />
            ) : (
              <tr key={section.id} className={section.id === selectedId ? 'selected' : undefined}>
                <td>{section.section_name}</td>
                <td>{semesterName(section.semester_id)}</td>
                <td>{instructorName(section.instructor_id)}</td>
                <td>{section.room ?? '—'}</td>
                <td>
                  <button type="button" onClick={() => onSelect(section.id)}>
                    Schedule &amp; roster
                  </button>{' '}
                  <button type="button" onClick={() => setEditingId(section.id)}>
                    Edit
                  </button>{' '}
                  <button type="button" onClick={() => remove(section)}>
                    Delete
                  </button>
                </td>
              </tr>
            ),
          )}
        </tbody>
      </table>
    </>
  );
}

function SectionFields({ form, setForm, semesters, instructors }) {
  const field = (name) => ({
    value: form[name],
    onChange: (e) => setForm({ ...form, [name]: e.target.value }),
  });
  return (
    <>
      <label>
        Semester
        <select required {...field('semester_id')}>
          <option value="">Choose…</option>
          {semesters.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Section name <input required {...field('section_name')} />
      </label>
      <label>
        Instructor
        <select {...field('instructor_id')}>
          <option value="">Unassigned</option>
          {instructors.map((i) => (
            <option key={i.id} value={i.id}>
              {i.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Room <input {...field('room')} />
      </label>
    </>
  );
}

const sectionBody = (form) => ({
  semester_id: form.semester_id,
  section_name: form.section_name,
  instructor_id: form.instructor_id || null,
  room: blankToNull(form.room),
});

function NewSectionForm({ course, semesters, instructors, onCreated }) {
  const { request } = useAuth();
  const empty = { semester_id: semesters[0]?.id ?? '', section_name: '', instructor_id: '', room: '' };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState(null);

  async function create(event) {
    event.preventDefault();
    setError(null);
    try {
      const created = await request(`/courses/${course.id}/sections`, {
        method: 'POST',
        body: sectionBody(form),
      });
      setForm(empty);
      onCreated(created);
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <form onSubmit={create} aria-label="New section">
      <fieldset>
        <legend>New {course.course_code} section</legend>
        {semesters.length === 0 && <p>Add a semester on the University page first.</p>}
        <SectionFields form={form} setForm={setForm} semesters={semesters} instructors={instructors} />
        <ErrorMessage error={error} />
        <button type="submit">Add section</button>
      </fieldset>
    </form>
  );
}

function EditSectionRow({ section, reference, onDone, onCancel }) {
  const { request } = useAuth();
  const [form, setForm] = useState({
    semester_id: section.semester_id,
    section_name: section.section_name,
    instructor_id: section.instructor_id ?? '',
    room: section.room ?? '',
  });
  const [error, setError] = useState(null);

  async function save(event) {
    event.preventDefault();
    setError(null);
    try {
      await request(`/sections/${section.id}`, { method: 'PATCH', body: sectionBody(form) });
      onDone();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <tr>
      <td colSpan={5}>
        <form onSubmit={save} aria-label={`Edit section ${section.section_name}`}>
          <SectionFields
            form={form}
            setForm={setForm}
            semesters={reference.semesters}
            instructors={reference.instructors}
          />
          <ErrorMessage error={error} />
          <button type="submit">Save</button>{' '}
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        </form>
      </td>
    </tr>
  );
}

function SectionDetail({ course, section, students }) {
  const title = `${course.course_code}-${section.section_name}`;
  return (
    <section aria-label={`Section ${title}`} className="detail">
      <h2>Section {title}</h2>
      <ScheduleEditor section={section} />
      <RosterEditor section={section} students={students} />
    </section>
  );
}

function ScheduleEditor({ section }) {
  const { request } = useAuth();
  const schedule = useLoad(
    () => request(`/sections/${section.id}/schedule`),
    `schedule:${section.id}`,
  );
  const empty = { day_of_week: 'Monday', start_time: '', end_time: '' };
  const [form, setForm] = useState(empty);
  const [error, setError] = useState(null);

  async function add(event) {
    event.preventDefault();
    setError(null);
    try {
      await request(`/sections/${section.id}/schedule`, { method: 'POST', body: form });
      setForm(empty);
      schedule.reload();
    } catch (caught) {
      setError(caught);
    }
  }

  async function remove(slot) {
    setError(null);
    try {
      await request(`/sections/${section.id}/schedule/${slot.id}`, { method: 'DELETE' });
      schedule.reload();
    } catch (caught) {
      setError(caught);
    }
  }

  return (
    <div>
      <h3>Weekly schedule</h3>
      <ErrorMessage error={schedule.error} />
      {schedule.data?.length === 0 && <p>No meeting times yet.</p>}
      {schedule.data?.length > 0 && (
        <table aria-label="Weekly schedule">
          <thead>
            <tr>
              <th>Day</th>
              <th>Start</th>
              <th>End</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {schedule.data.map((slot) => (
              <tr key={slot.id}>
                <td>{slot.day_of_week}</td>
                <td>{slot.start_time}</td>
                <td>{slot.end_time}</td>
                <td>
                  <button type="button" onClick={() => remove(slot)}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <form onSubmit={add} aria-label="Add meeting time">
        <label>
          Day
          <select
            value={form.day_of_week}
            onChange={(e) => setForm({ ...form, day_of_week: e.target.value })}
          >
            {DAYS.map((day) => (
              <option key={day}>{day}</option>
            ))}
          </select>
        </label>
        <label>
          Start{' '}
          <input
            type="time"
            required
            value={form.start_time}
            onChange={(e) => setForm({ ...form, start_time: e.target.value })}
          />
        </label>
        <label>
          End{' '}
          <input
            type="time"
            required
            value={form.end_time}
            onChange={(e) => setForm({ ...form, end_time: e.target.value })}
          />
        </label>
        <ErrorMessage error={error} />
        <button type="submit">Add meeting time</button>
      </form>
    </div>
  );
}

function RosterEditor({ section, students }) {
  const { request } = useAuth();
  const enrollments = useLoad(
    () => request(`/sections/${section.id}/enrollments`),
    `enrollments:${section.id}`,
  );
  const [studentId, setStudentId] = useState('');
  const [error, setError] = useState(null);
  const [pendingDrop, setPendingDrop] = useState(null);
  const [droppingIds, setDroppingIds] = useState([]);
  const rosterHeadingRef = useRef(null);
  const byId = new Map(students.map((s) => [s.id, s]));
  const enrolledIds = new Set(
    (enrollments.data ?? []).filter((e) => e.status === 'enrolled').map((e) => e.student_id),
  );
  const candidates = students.filter((s) => s.status === 'active' && !enrolledIds.has(s.id));

  async function enroll(id) {
    setError(null);
    try {
      await request(`/sections/${section.id}/roster`, { method: 'POST', body: { student_id: id } });
      setStudentId('');
      enrollments.reload();
    } catch (caught) {
      setError(caught);
    }
  }

  async function drop(enrollment) {
    setPendingDrop(null);
    setDroppingIds((ids) => [...ids, enrollment.id]);
    setError(null);
    try {
      await request(`/sections/${section.id}/roster/${enrollment.student_id}`, { method: 'DELETE' });
      enrollments.reload();
    } catch (caught) {
      setError(caught);
    } finally {
      setDroppingIds((ids) => ids.filter((id) => id !== enrollment.id));
    }
  }

  return (
    <div>
      <h3 ref={rosterHeadingRef} tabIndex={-1}>Roster</h3>
      <ErrorMessage error={enrollments.error} />
      <ErrorMessage error={error} />
      {enrollments.data?.length === 0 && <p>No students enrolled yet.</p>}
      {enrollments.data?.length > 0 && (
        <table aria-label="Roster">
          <thead>
            <tr>
              <th>Student</th>
              <th>Number</th>
              <th>Status</th>
              <th>Enrolled</th>
              <th>Dropped</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {enrollments.data.map((enrollment) => {
              const student = byId.get(enrollment.student_id);
              return (
                <tr key={enrollment.id}>
                  <td>{student?.name ?? enrollment.student_id}</td>
                  <td>{student?.student_number ?? '—'}</td>
                  <td>{enrollment.status}</td>
                  <td>{when(enrollment.enrolled_at)}</td>
                  <td>{when(enrollment.dropped_at)}</td>
                  <td>
                    {enrollment.status === 'enrolled' ? (
                      <button
                        type="button"
                        disabled={droppingIds.includes(enrollment.id)}
                        onClick={() => setPendingDrop(enrollment)}
                      >
                        Drop
                      </button>
                    ) : (
                      <button type="button" onClick={() => enroll(enrollment.student_id)}>
                        Re-enroll
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <form
        aria-label="Enroll student"
        onSubmit={(event) => {
          event.preventDefault();
          if (studentId) enroll(studentId);
        }}
      >
        <label>
          Student
          <select required value={studentId} onChange={(e) => setStudentId(e.target.value)}>
            <option value="">Choose a student…</option>
            {candidates.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.student_number})
              </option>
            ))}
          </select>
        </label>
        <button type="submit">Enroll</button>
      </form>
      {pendingDrop && (
        <ConfirmDropDialog
          studentName={byId.get(pendingDrop.student_id)?.name ?? pendingDrop.student_id}
          fallbackFocusRef={rosterHeadingRef}
          onCancel={() => setPendingDrop(null)}
          onConfirm={() => drop(pendingDrop)}
        />
      )}
    </div>
  );
}
