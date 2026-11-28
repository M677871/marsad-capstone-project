import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useVisibleSections } from '../../../shared/api/sections.js';
import { useAuth } from '../../../shared/auth/context.js';
import { ConfirmAction } from '../../../shared/ui/ConfirmAction.jsx';
import { EmptyState, ErrorMessage, Loading, SectionLabel, ScrollRegion } from '../../../shared/ui/Pieces.jsx';
import { TODAY_KEY } from '../../../shared/api/query-keys.js';
import {
  ADHOC_SESSIONS_KEY,
  CURRENT_SESSION_KEY,
  createAdhocSession,
  deleteAdhocSession,
  useAdhocSessions,
} from '../services/attendance.service.js';
import { calendarDay, localToday } from '../utils/schedule-time.js';

const emptyForm = () => ({ section_id: '', date: localToday(), start_time: '', end_time: '' });

export function ExtraSessions() {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState(null);
  const [added, setAdded] = useState(false);
  const [pendingRemoval, setPendingRemoval] = useState(null);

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
      setForm(emptyForm());
      setError(null);
      setAdded(true);
      invalidate();
    },
    onError: (err) => {
      setAdded(false);
      setError(err);
    },
  });

  const remove = useMutation({
    mutationFn: (id) => deleteAdhocSession(request, id),
    onMutate: () => setAdded(false),
    onSuccess: () => {
      setError(null);
      invalidate();
    },
    onError: setError,
  });

  const field = (name) => ({
    value: form[name],
    onChange: (event) => {
      setAdded(false);
      setForm({ ...form, [name]: event.target.value });
    },
  });

  const timesBackwards =
    form.start_time !== '' && form.end_time !== '' && form.end_time <= form.start_time;

  const rows = adhoc.data ?? [];
  return (
    <section id="extra-sessions" aria-label="Extra sessions" className="card attendance-block">
      <SectionLabel>Extra sessions</SectionLabel>
      <p className="section-intro">
        A class outside the SIS timetable, such as a make-up lecture. It stays in Marsad and appears
        under Right now when it starts.
      </p>
      <ErrorMessage error={error ?? adhoc.error ?? sections.error} />

      {adhoc.isLoading && (
        <Loading shape="table" rows={2}>
          Loading extra sessions…
        </Loading>
      )}
      {adhoc.isSuccess && rows.length === 0 && (
        <EmptyState compact icon="calendar" title="No extra sessions scheduled." />
      )}
      {rows.length > 0 && (
        <ScrollRegion label="Scheduled extra sessions">
          <table className="data extra-list">
            <thead>
              <tr>
                <th scope="col">Course</th>
                <th scope="col">Section</th>
                <th scope="col">Date</th>
                <th scope="col">Time</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((item) => (
                <tr key={item.id}>
                  <td>
                    <strong>{item.course.course_code}</strong>
                  </td>
                  <td>{item.section.section_name}</td>
                  <td>{calendarDay(item.date)}</td>
                  <td>
                    {item.start_time}–{item.end_time}
                  </td>
                  <td className="row-end">
                    <button
                      type="button"
                      onClick={() => setPendingRemoval(item)}
                      disabled={remove.isPending && remove.variables === item.id}
                    >
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}

      <form
        className="stack extra-form"
        aria-label="Create extra session"
        onSubmit={(event) => {
          event.preventDefault();
          if (!timesBackwards) create.mutate(form);
        }}
      >
        <label className="field-grow">
          Course and section
          <select required {...field('section_id')}>
            <option value="">Choose a section…</option>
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
          <input
            type="time"
            required
            aria-invalid={timesBackwards}
            aria-describedby={timesBackwards ? 'extra-times-error' : undefined}
            {...field('end_time')}
          />
        </label>
        <button
          type="submit"
          className="primary"
          disabled={create.isPending || timesBackwards}
          aria-busy={create.isPending}
        >
          {create.isPending ? 'Adding…' : 'Add extra session'}
        </button>
      </form>
      {timesBackwards && (
        <p id="extra-times-error" className="field-error">
          The end time must be after the start time.
        </p>
      )}
      {added && (
        <p role="status" className="success extra-added">
          Extra session added.
        </p>
      )}
      {pendingRemoval && (
        <ConfirmAction
          title="Remove extra session?"
          action="Remove session"
          onCancel={() => setPendingRemoval(null)}
          onConfirm={() => {
            remove.mutate(pendingRemoval.id);
            setPendingRemoval(null);
          }}
        >
          {pendingRemoval.course.course_code}, section {pendingRemoval.section.section_name}, on{' '}
          {calendarDay(pendingRemoval.date)}.
        </ConfirmAction>
      )}
    </section>
  );
}
