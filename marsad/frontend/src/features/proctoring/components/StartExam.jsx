import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useVisibleSections } from '../../../shared/api/sections.js';
import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, Loading, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import RecordingNotice from './RecordingNotice.jsx';
import { EXAMS_KEY, startExam } from '../services/proctoring.service.js';

export function StartExam({ onStarted }) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ duration_minutes: 120, grace_minutes: 15 });
  const [chosen, setChosen] = useState([]);
  const [error, setError] = useState(null);

  const sections = useVisibleSections();

  const start = useMutation({
    mutationFn: () => startExam(request, { ...form, section_ids: chosen }),
    onSuccess: (data) => {
      setError(null);
      queryClient.invalidateQueries({ queryKey: EXAMS_KEY });
      onStarted(data.exam.id);
    },
    onError: setError,
  });

  const toggle = (id) =>
    setChosen((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );

  return (
    <section aria-label="Start an exam" className="card">
      <SectionLabel>Start an exam</SectionLabel>
      <p className="meta">
        Choose every section sitting in the hall. Cameras start recognising students at once, and
        the register settles when the grace window ends.
      </p>
      <RecordingNotice />
      <ErrorMessage error={error ?? sections.error} />
      {error?.details?.students && (
        <ul className="error">
          {error.details.students.map((name) => (
            <li key={name}>{name}</li>
          ))}
        </ul>
      )}

      <fieldset>
        <legend className="section-label">Sections</legend>
        {sections.isLoading && <Loading>Loading sections…</Loading>}
        {sections.isSuccess && sections.data.length === 0 && <p className="meta">No sections are available for an exam.</p>}
        {(sections.data ?? []).map((section) => (
          <label key={section.id} className="checkbox">
            <input
              type="checkbox"
              checked={chosen.includes(section.id)}
              onChange={() => toggle(section.id)}
            />
            {section.course.course_code}-{section.section_name}
          </label>
        ))}
      </fieldset>

      <form
        className="stack"
        aria-label="Exam settings"
        onSubmit={(event) => {
          event.preventDefault();
          start.mutate();
        }}
      >
        <label>
          Duration (minutes)
          <input
            type="number"
            min="5"
            max="480"
            aria-label="Duration"
            value={form.duration_minutes}
            onChange={(e) => setForm({ ...form, duration_minutes: Number(e.target.value) })}
          />
        </label>
        <label>
          Grace window (minutes)
          <input
            type="number"
            min="0"
            max="120"
            aria-label="Grace window"
            value={form.grace_minutes}
            onChange={(e) => setForm({ ...form, grace_minutes: Number(e.target.value) })}
          />
        </label>
        <button type="submit" className="primary" disabled={chosen.length === 0 || start.isPending}>
          {start.isPending ? 'Starting…' : 'Start exam'}
        </button>
      </form>
      <p className="meta">
        Latecomers are still recognised during the grace window. When it closes, anyone not seen
        is marked absent and both they and their own instructor are emailed.
      </p>
    </section>
  );
}
