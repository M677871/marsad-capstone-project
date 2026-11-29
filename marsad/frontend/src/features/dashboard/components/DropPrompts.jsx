import { useMutation, useMutationState, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ConfirmAction } from '../../../shared/ui/ConfirmAction.jsx';
import { Card, ErrorMessage, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { NOTIFICATIONS_KEY } from '../../../shared/api/query-keys.js';
import { DROP_PROMPTS_KEY, answerDropPrompt, useDropPrompts } from '../services/dashboard.service.js';

const DROP_DECISION_KEY = [...DROP_PROMPTS_KEY, 'decision'];

function byCourse(prompts) {
  const groups = new Map();
  for (const prompt of prompts) {
    const group = groups.get(prompt.course.id) ?? { course: prompt.course, prompts: [] };
    group.prompts.push(prompt);
    groups.set(prompt.course.id, group);
  }
  return [...groups.values()];
}

export default function DropPrompts() {
  const { me, request } = useAuth();
  const queryClient = useQueryClient();
  const [error, setError] = useState(null);
  const [pendingDrop, setPendingDrop] = useState(null);
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const prompts = useDropPrompts(isTeaching);
  const deciding = useMutationState({
    filters: { mutationKey: DROP_DECISION_KEY, status: 'pending' },
    select: (mutation) => mutation.state.variables.id,
  });

  const decide = useMutation({
    mutationKey: DROP_DECISION_KEY,
    mutationFn: ({ id, decision }) => answerDropPrompt(request, id, decision),
    onSuccess: () => {
      setError(null);
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: DROP_PROMPTS_KEY }),
        queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_KEY }),
      ]);
    },
    onError: (cause) => {
      setError(cause);
      return queryClient.invalidateQueries({ queryKey: DROP_PROMPTS_KEY });
    },
  });

  const open = prompts.data ?? [];
  if (!isTeaching || open.length === 0) return null;

  return (
    <section aria-label="Drop decisions">
      <SectionLabel>Needs your decision</SectionLabel>
      <ErrorMessage error={error ?? prompts.error} />
      {byCourse(open).map(({ course, prompts: group }) => (
        <Card key={course.id} role="group" aria-label={`Drop decisions for ${course.course_code}`}>
          <StatusPill tone="warning">
            {group.length} student{group.length === 1 ? '' : 's'}
          </StatusPill>
          <h3>
            {course.course_code} — {course.course_name}
          </h3>
          <p className="meta">
            Yes removes the student from the course in the SIS first, then here. No sends them a
            reminder and asks you again after further absences.
          </p>
          <ul className="decisions">
            {group.map((prompt) => (
              <li key={prompt.id}>
                {prompt.status === 'sis_failed' && (
                  <StatusPill tone="danger">The SIS refused the last attempt</StatusPill>
                )}
                <p>{prompt.message}</p>
                <p className="meta">
                  {prompt.student_number} · section {prompt.section_name}
                </p>
                {prompt.last_error && (
                  <p className="error">
                    {prompt.last_error} — nothing was changed in Marsad, so you can try again.
                  </p>
                )}
                <div className="row">
                  <button
                    type="button"
                    className="danger-outline"
                    disabled={deciding.includes(prompt.id)}
                    onClick={() => setPendingDrop(prompt)}
                  >
                    Yes, drop {prompt.student_name}
                  </button>
                  <button
                    type="button"
                    disabled={deciding.includes(prompt.id)}
                    onClick={() => decide.mutate({ id: prompt.id, decision: 'no' })}
                  >
                    No, keep {prompt.student_name}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      ))}
      {pendingDrop && (
        <ConfirmAction
          title="Drop Student"
          action="Yes, Drop Student"
          cancelAction="No, Cancel"
          closeLabel="Close"
          onCancel={() => setPendingDrop(null)}
          onConfirm={() => {
            decide.mutate({ id: pendingDrop.id, decision: 'yes' });
            setPendingDrop(null);
          }}
        >
          Are you sure you want to drop this student?
          <br />{' '}
          <strong>{pendingDrop.student_name}</strong> · {pendingDrop.course.course_code} · section {pendingDrop.section_name}
        </ConfirmAction>
      )}
    </section>
  );
}
