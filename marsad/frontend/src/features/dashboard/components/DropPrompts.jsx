import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { Card, ErrorMessage, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { NOTIFICATIONS_KEY } from '../../../shared/api/query-keys.js';
import { DROP_PROMPTS_KEY, answerDropPrompt, useDropPrompts } from '../services/dashboard.service.js';

/** Prompts grouped by course, each group and each prompt in the order the API returned them. */
function byCourse(prompts) {
  const groups = new Map();
  for (const prompt of prompts) {
    const group = groups.get(prompt.course.id) ?? { course: prompt.course, prompts: [] };
    group.prompts.push(prompt);
    groups.set(prompt.course.id, group);
  }
  return [...groups.values()];
}

/**
 * Drop decision prompts (spec §4.6).
 *
 * These are deliberately **in the platform only** — never emailed — because they are a decision
 * somebody has to actively make, not a notice to read later. They stay on the dashboard until
 * answered, which is why this renders nothing at all when there are none.
 *
 * A whole section can cross the threshold on the same day, so prompts are grouped under their
 * course. The decision itself stays per student, with no "drop all": each Yes removes a person
 * from a course at the registrar, and that is not something to do in bulk.
 *
 * "Yes" drops the student in the SIS first and only then in Mrsad. When the SIS refuses, the
 * prompt stays open with the error shown, because a student dropped here but still enrolled at
 * the registrar would be worse than not dropping them at all.
 */
export default function DropPrompts() {
  const { me, request } = useAuth();
  const queryClient = useQueryClient();
  const [error, setError] = useState(null);
  const [deciding, setDeciding] = useState(null);
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const prompts = useDropPrompts(isTeaching);

  const decide = useMutation({
    mutationFn: ({ id, decision }) => answerDropPrompt(request, id, decision),
    onMutate: ({ id }) => setDeciding(id),
    onSuccess: () => {
      setError(null);
      setDeciding(null);
      queryClient.invalidateQueries({ queryKey: DROP_PROMPTS_KEY });
      queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_KEY });
    },
    onError: (cause) => {
      setDeciding(null);
      setError(cause);
      queryClient.invalidateQueries({ queryKey: DROP_PROMPTS_KEY });
    },
  });

  const open = prompts.data ?? [];
  if (!isTeaching || open.length === 0) return null;

  return (
    <section aria-label="Drop decisions">
      <SectionLabel>Needs your decision</SectionLabel>
      <ErrorMessage error={error} />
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
                    {prompt.last_error} — nothing was changed in Mrsad, so you can try again.
                  </p>
                )}
                <div className="row">
                  <button
                    type="button"
                    className="primary"
                    disabled={deciding === prompt.id}
                    onClick={() => decide.mutate({ id: prompt.id, decision: 'yes' })}
                  >
                    Yes, drop {prompt.student_name}
                  </button>
                  <button
                    type="button"
                    disabled={deciding === prompt.id}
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
    </section>
  );
}
