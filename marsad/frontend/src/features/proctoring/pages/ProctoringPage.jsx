import { useState } from 'react';

import { useUnreviewedFlagCount } from '../../../shared/api/flags.js';
import { useAuth } from '../../../shared/auth/context.js';
import {
  Card,
  EmptyState,
  ErrorMessage,
  Loading,
  PageHeader,
  SectionLabel,
  StatusBadge,
  StatusPill,
} from '../../../shared/ui/Pieces.jsx';
import { useExamsAwaitingReview, useRunningExams } from '../services/proctoring.service.js';
import { time } from '../utils/proctoring-format.js';
import { StartExam } from '../components/StartExam.jsx';
import { LiveExam } from '../components/LiveExam.jsx';

const flagsText = (count) => `${count} ${count === 1 ? 'flag' : 'flags'} to review`;

function FlagCounter({ flags }) {
  if (!flags.loaded) return null;
  return flags.total > 0 ? (
    <StatusBadge severity="critical" className="counter">
      {flagsText(flags.total)}
    </StatusBadge>
  ) : (
    <StatusBadge severity="success" icon="success" className="counter">
      All flags reviewed
    </StatusBadge>
  );
}

export default function Proctoring() {
  const { me } = useAuth();
  const [openExam, setOpenExam] = useState(null);
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const active = useRunningExams(isTeaching);
  const awaitingReview = useExamsAwaitingReview(isTeaching);
  const flags = useUnreviewedFlagCount({ subscribe: false });

  if (me && !isTeaching) {
    return (
      <>
        <PageHeader title="Proctoring" />
        <p className="notice">
          Exam attendance is taken automatically by the room cameras. If you are marked absent
          you will be emailed, and your own records appear under Reports.
        </p>
      </>
    );
  }

  const exams = active.data ?? [];
  const toReview = awaitingReview.data ?? [];
  const loading = active.isLoading || awaitingReview.isLoading;
  return (
    <>
      <PageHeader title="Proctoring" aside={isTeaching && <FlagCounter flags={flags} />} />
      <ErrorMessage error={active.error ?? awaitingReview.error} />
      {loading && (
        <Loading shape="cards" rows={1}>
          Checking exams…
        </Loading>
      )}

      {openExam ? (
        <LiveExam examId={openExam} onClosed={() => setOpenExam(null)} />
      ) : (
        <>
          {exams.length > 0 && (
            <section aria-label="Running exams">
              <SectionLabel>Running now</SectionLabel>
              <div className="session-grid">
                {exams.map((exam) => {
                  const open = flags.perExam.get(exam.id) ?? 0;
                  return (
                    <Card key={exam.id} className={`exam-card ${open > 0 ? 'has-flags' : ''}`.trim()}>
                      <div className="session-tags">
                        <StatusPill tone={exam.status === 'pre_attendance' ? 'warning' : 'success'}>
                          {exam.status === 'pre_attendance' ? 'Students arriving' : 'Monitoring'}
                        </StatusPill>
                        {open > 0 && <StatusBadge severity="critical">{flagsText(open)}</StatusBadge>}
                      </div>
                      <h3>{exam.courses.map((c) => c.course_code).join(' + ')}</h3>
                      <p className="meta">
                        {exam.present_count} of {exam.roster_count} present
                        {exam.status === 'pre_attendance' &&
                          ` · register settles at ${time(exam.grace_closes_at)}`}
                      </p>
                      <div className="card-actions">
                        <button type="button" className="primary" onClick={() => setOpenExam(exam.id)}>
                          Open
                        </button>
                      </div>
                    </Card>
                  );
                })}
              </div>
            </section>
          )}
          {toReview.length > 0 && (
            <section aria-label="Ended exams to review">
              <SectionLabel>Ended — flags still to review</SectionLabel>
              <div className="session-grid">
                {toReview.map((exam) => (
                  <Card key={exam.id} className="exam-card">
                    <div className="session-tags">
                      <StatusBadge severity="warning">{exam.unreviewed_count} to review</StatusBadge>
                    </div>
                    <h3>{exam.courses.map((c) => c.course_code).join(' + ')}</h3>
                    <p className="meta">Ended {new Date(exam.ended_at).toLocaleString()}</p>
                    <div className="card-actions">
                      <button type="button" onClick={() => setOpenExam(exam.id)}>
                        Review flags
                      </button>
                    </div>
                  </Card>
                ))}
              </div>
            </section>
          )}
          {active.isSuccess && awaitingReview.isSuccess && exams.length === 0 && toReview.length === 0 && (
            <EmptyState icon="camera" title="No exam is running" role="region" aria-label="No exams">
              Start one below. Flags from an exam appear here until each one has been reviewed.
            </EmptyState>
          )}
          <StartExam onStarted={setOpenExam} />
        </>
      )}
    </>
  );
}
