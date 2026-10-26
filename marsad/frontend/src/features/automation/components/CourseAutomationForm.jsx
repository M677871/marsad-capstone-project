import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage } from '../../../shared/components/Pieces.jsx';
import { automationConfigKey, saveAutomationConfig, useAutomationConfig } from '../services/automation.service.js';

export function CourseAutomationForm({ courseId }) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(null);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);

  const config = useAutomationConfig(courseId);

  // Derived rather than synced in an effect: `form` holds the director's unsaved edits, and
  // until they touch anything the saved values (or the defaults) are what is shown.
  const values =
    form ??
    (config.data && {
      warning_threshold: config.data.warning_threshold,
      drop_threshold: config.data.drop_threshold,
      re_ask_interval: config.data.re_ask_interval,
    });

  const save = useMutation({
    mutationFn: (body) => saveAutomationConfig(request, courseId, body),
    onSuccess: () => {
      setError(null);
      setSaved(true);
      queryClient.invalidateQueries({ queryKey: automationConfigKey(courseId) });
    },
    onError: (cause) => {
      setSaved(false);
      setError(cause);
    },
  });

  if (!values) return <p>Loading…</p>;

  const number = (name) => ({
    type: 'number',
    min: 1,
    max: 100,
    required: true,
    value: values[name],
    onChange: (event) => {
      setSaved(false);
      setForm({ ...values, [name]: Number(event.target.value) });
    },
  });

  return (
    <>
      {config.data?.is_default && (
        <p className="meta">
          Not configured yet, so this course uses the standard thresholds below.
        </p>
      )}
      <ErrorMessage error={error} />
      <form
        className="stack"
        aria-label="Absence automation"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(values);
        }}
      >
        <label>
          Warning after
          <input aria-label="Warning threshold" {...number('warning_threshold')} />
        </label>
        <label>
          Ask to drop after
          <input aria-label="Drop threshold" {...number('drop_threshold')} />
        </label>
        <label>
          Ask again every
          <input aria-label="Re-ask interval" {...number('re_ask_interval')} />
        </label>
        <button type="submit" className="primary" disabled={save.isPending}>
          {save.isPending ? 'Saving…' : 'Save'}
        </button>
      </form>

      <ul className="meta">
        <li>
          At <strong>{values.warning_threshold}</strong> absences the student and their instructor
          each get an email and a WhatsApp message. This happens once.
        </li>
        <li>
          At <strong>{values.drop_threshold}</strong> absences the instructor is asked, inside
          Mrsad, whether to drop the student. Nothing is sent to the student at this point.
        </li>
        <li>
          If they answer no, the student gets a reminder and the question returns after every{' '}
          <strong>{values.re_ask_interval}</strong> further absence
          {values.re_ask_interval === 1 ? '' : 's'}.
        </li>
      </ul>

      {saved && (
        <p className="success" role="status">
          Saved. These thresholds apply from the next absence onwards.
        </p>
      )}
    </>
  );
}
