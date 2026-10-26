import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useVisibleSections } from '../../../shared/api/sections.js';
import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, SectionLabel } from '../../../shared/components/Pieces.jsx';
import { TODAY_KEY } from '../../dashboard/services/dashboard.service.js';
import {
  ADHOC_SESSIONS_KEY,
  CURRENT_SESSION_KEY,
  createAdhocSession,
  deleteAdhocSession,
  useAdhocSessions,
} from '../services/attendance.service.js';

/** Spec §4.11 B: an extra session outside the regular SIS schedule, created here in Mrsad. */
export function ExtraSessions() {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ section_id: '', date: '', start_time: '', end_time: '' });
  const [error, setError] = useState(null);

  const sections = useVisibleSections();
  const adhoc = useAdhocSessions();

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ADHOC_SESSIONS_KEY });
    queryClient.invalidateQueries({ queryKey: TODAY_KEY });
    queryClient.invalidateQueries({ queryKey: CURRENT_SESSION_KEY });
  };

  const create = useMutation({
    mutationFn: (body) => createAdhocSession(request, body),
    onSuccess: () => {
      setForm({ section_id: '', date: '', start_time: '', end_time: '' });
      setError(null);
      invalidate();
    },
    onError: setError,
  });

  const remove = useMutation({
    mutationFn: (id) => deleteAdhocSession(request, id),
    onSuccess: invalidate,
    onError: setError,
  });

  const field = (name) => ({
    value: form[name],
    onChange: (event) => setForm({ ...form, [name]: event.target.value }),
  });

  return (
    <section aria-label="Extra sessions">
      <SectionLabel>Extra sessions</SectionLabel>
      <ErrorMessage error={error} />
      {adhoc.data?.length > 0 && (
        <table className="data">
          <thead>
            <tr>
              <th>Course</th>
              <th>Section</th>
              <th>Date</th>
              <th>Time</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {adhoc.data.map((item) => (
              <tr key={item.id}>
                <td>{item.course.course_code}</td>
                <td>{item.section.section_name}</td>
                <td>{item.date}</td>
                <td>
                  {item.start_time}–{item.end_time}
                </td>
                <td>
                  <button type="button" onClick={() => remove.mutate(item.id)}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <form
        className="stack"
        aria-label="Create extra session"
        onSubmit={(event) => {
          event.preventDefault();
          create.mutate(form);
        }}
      >
        <label>
          Course and section
          {/* Only what this instructor actually teaches (spec §4.11 B). */}
          <select required {...field('section_id')}>
            <option value="">Choose…</option>
            {(sections.data ?? []).map((section) => (
              <option key={section.id} value={section.id}>
                {section.course.course_code}-{section.section_name} ({section.semester.name})
              </option>
            ))}
          </select>
        </label>
        <label>
          Date
          <input type="date" required {...field('date')} />
        </label>
        <label>
          Start
          <input type="time" required {...field('start_time')} />
        </label>
        <label>
          End
          <input type="time" required {...field('end_time')} />
        </label>
        <button type="submit" className="primary" disabled={create.isPending}>
          Add extra session
        </button>
      </form>
    </section>
  );
}
