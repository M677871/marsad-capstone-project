import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { Card, ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import { useExamsAwaitingReview, useRunningExams } from '../services/proctoring.service.js';
import { time } from '../utils/proctoring-format.js';
import { StartExam } from '../components/StartExam.jsx';
import { LiveExam } from '../components/LiveExam.jsx';

/**
 * Exam proctoring (spec §4.5).
 *
 * The page is built around one idea: **the system never says anybody cheated.** It says a
 * condition persisted long enough to be worth a look, and an instructor decides. So every event
 * arrives as "unreviewed" with Confirm and Dismiss side by side, and the wording throughout is
 * "flagged for review", never "caught" or "violation".
 *
 * Pre-attendance and monitoring are visually different because they mean different things: one
 * is a register filling up, the other is a watch list.
 */
export default function Proctoring() {
  const { me } = useAuth();
  const [openExam, setOpenExam] = useState(null);
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const active = useRunningExams(isTeaching);
  // An exam leaves the running list when it ends, but its flags still need a person: it stays
  // here until every one of them is confirmed or dismissed.
  const awaitingReview = useExamsAwaitingReview(isTeaching);

  if (me && !isTeaching) {
    return (
      <>
        <h1>Proctoring</h1>
        <p className="notice">
          Exam attendance is taken automatically by the room cameras. If you are marked absent
          you will be emailed, and your own records appear under Reports.
        </p>
      </>
    );
  }

  const exams = active.data ?? [];
  return (
    <>
      <h1>Proctoring</h1>
      <ErrorMessage error={active.error} />

      {openExam ? (
        <LiveExam examId={openExam} onClosed={() => setOpenExam(null)} />
      ) : (
        <>
          {exams.length > 0 && (
            <section aria-label="Running exams">
              <SectionLabel>Running now</SectionLabel>
              {exams.map((exam) => (
                <Card key={exam.id}>
                  <StatusPill tone={exam.status === 'pre_attendance' ? 'warning' : 'success'}>
                    {exam.status === 'pre_attendance' ? 'Students arriving' : 'Monitoring'}
                  </StatusPill>
                  <h3>{exam.courses.map((c) => c.course_code).join(' + ')}</h3>
                  <p className="meta">
                    {exam.present_count} of {exam.roster_count} present
                    {exam.status === 'pre_attendance' &&
                      ` · register settles at ${time(exam.grace_closes_at)}`}
                  </p>
                  <button type="button" className="primary" onClick={() => setOpenExam(exam.id)}>
                    Open
                  </button>
                </Card>
              ))}
            </section>
          )}
          {(awaitingReview.data ?? []).length > 0 && (
            <section aria-label="Ended exams to review">
              <SectionLabel>Ended — flags still to review</SectionLabel>
              {awaitingReview.data.map((exam) => (
                <Card key={exam.id}>
                  <StatusPill tone="warning">
                    {exam.unreviewed_count} to review
                  </StatusPill>
                  <h3>{exam.courses.map((c) => c.course_code).join(' + ')}</h3>
                  <p className="meta">Ended {new Date(exam.ended_at).toLocaleString()}</p>
                  <button type="button" onClick={() => setOpenExam(exam.id)}>
                    Review flags
                  </button>
                </Card>
              ))}
            </section>
          )}
          <StartExam onStarted={setOpenExam} />
        </>
      )}
    </>
  );
}
