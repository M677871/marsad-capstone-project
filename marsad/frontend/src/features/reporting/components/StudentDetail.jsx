import { useEffect, useRef } from 'react';

import { ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import { useStudentDetail } from '../services/reporting.service.js';
import {
  PROMPT_LABEL,
  THRESHOLD,
  cellView,
  markedBy,
  onlyTime,
  percent,
  shortDate,
  when,
} from '../utils/present.js';
import { EventTable } from './EventTable.jsx';

/**
 * One student's whole record in this course: every session, the absence-automation history
 * (warning, drop prompts and decisions, every notice and whether it was really sent), each exam
 * with anything flagged for review, and every manual change.
 */
export default function StudentDetail({ filters, studentId, onClose }) {
  const detail = useStudentDetail(filters, studentId);
  const data = detail.data;
  const closeRef = useRef(null);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (event) => event.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const title = data ? `${data.student.name} (${data.student.student_number})` : 'Student';
  return (
    <div className="drawer-backdrop">
      <aside role="dialog" aria-modal="true" aria-label={title} className="drawer">
        <div className="drawer-head">
          <h2>{title}</h2>
          <button type="button" ref={closeRef} onClick={onClose}>
            Close
          </button>
        </div>
        <ErrorMessage error={detail.error} />
        {!data ? (
          !detail.error && <p className="meta">Loading…</p>
        ) : (
          <>
            <Summary data={data} />
            <Timeline timeline={data.timeline} />
            <Automation data={data} />
            <Exams exams={data.exams} />
            <Overrides overrides={data.overrides} />
          </>
        )}
      </aside>
    </div>
  );
}

function Summary({ data }) {
  const { student, thresholds } = data;
  const threshold = THRESHOLD[student.threshold_status];
  return (
    <section aria-label="Summary" className="drawer-section">
      <p className="meta">
        Section {student.section_name} ·{' '}
        {student.enrollment_status === 'dropped' ? `dropped ${when(student.dropped_at)}` : 'enrolled'}
      </p>
      <div className="drawer-figures">
        <Figure label="Absences" value={student.absences} />
        <Figure label="Attendance" value={percent(student.attendance_rate)} note={`of ${student.occasions}`} />
        <Figure label="Exam absences" value={student.exam_absences} />
        <Figure label="Flagged for review" value={student.flags} />
      </div>
      <StatusPill tone={threshold.tone}>{threshold.label}</StatusPill>{' '}
      <span className="meta">
        warning at {thresholds.warning}, drop at {thresholds.drop}
      </span>
    </section>
  );
}

function Figure({ label, value, note }) {
  return (
    <div>
      <p className="section-label">{label}</p>
      <p className="figure small">
        {value} {note && <span className="meta">{note}</span>}
      </p>
    </div>
  );
}

function Timeline({ timeline }) {
  return (
    <section className="drawer-section">
      <SectionLabel>Attendance timeline</SectionLabel>
      {timeline.length === 0 ? (
        <p className="meta">No sessions yet.</p>
      ) : (
        <div className="dt-scroll">
          <table aria-label="Attendance timeline" className="dt-table">
            <thead>
              <tr>
                <th scope="col">Session</th>
                <th scope="col">Status</th>
                <th scope="col">Recorded</th>
                <th scope="col">Confidence</th>
                <th scope="col">Marked by</th>
              </tr>
            </thead>
            <tbody>
              {timeline.map(({ session, cell }) => {
                const view = cellView(cell, { inSession: true, finalized: session.finalized });
                return (
                  <tr key={session.session_id}>
                    <td>
                      {shortDate(session.session_date)} {onlyTime(session.start_time)}
                      {!session.finalized && <span className="badge-draft">Draft</span>}
                    </td>
                    <td>
                      <span className={`mcell ${view.kind}`} aria-hidden="true">
                        {view.symbol}
                      </span>{' '}
                      {view.text}
                    </td>
                    <td>{cell ? onlyTime(cell.timestamp) : '—'}</td>
                    <td>{cell?.confidence != null ? `${Math.round(cell.confidence * 100)}%` : '—'}</td>
                    <td>{markedBy(cell)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Automation({ data }) {
  const { student, prompts, notifications } = data;
  return (
    <section className="drawer-section">
      <SectionLabel>Absence automation</SectionLabel>
      <p>
        Warning letter:{' '}
        {student.warning_sent_at ? <strong>sent {when(student.warning_sent_at)}</strong> : 'not sent'}
        {data.count_at_last_no != null && (
          <span className="meta"> · last answered No at {data.count_at_last_no} absences</span>
        )}
      </p>
      {prompts.length === 0 ? (
        <p className="meta">No drop decision has been asked for.</p>
      ) : (
        <table aria-label="Drop decisions" className="dt-table">
          <thead>
            <tr>
              <th scope="col">Asked</th>
              <th scope="col">At absences</th>
              <th scope="col">Decision</th>
              <th scope="col">Decided</th>
            </tr>
          </thead>
          <tbody>
            {prompts.map((prompt) => (
              <tr key={prompt.id}>
                <td>{when(prompt.created_at)}</td>
                <td>{prompt.absence_count}</td>
                <td>
                  {PROMPT_LABEL[prompt.status] ?? prompt.status}
                  {prompt.last_error && <span className="meta"> — {prompt.last_error}</span>}
                </td>
                <td>
                  {prompt.decided_at ? when(prompt.decided_at) : '—'}
                  {prompt.decided_by_name && <span className="meta"> by {prompt.decided_by_name}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <SectionLabel>Notices</SectionLabel>
      {notifications.length === 0 ? (
        <p className="meta">No notice has been sent about this student.</p>
      ) : (
        <table aria-label="Notices" className="dt-table">
          <thead>
            <tr>
              <th scope="col">What</th>
              <th scope="col">To</th>
              <th scope="col">Channel</th>
              <th scope="col">Status</th>
              <th scope="col">When</th>
            </tr>
          </thead>
          <tbody>
            {notifications.map((notice) => (
              <tr key={notice.id}>
                <td>{notice.type.replaceAll('_', ' ')}</td>
                <td>{notice.recipient_type}</td>
                <td>{notice.channel}</td>
                <td>
                  <StatusPill tone={notice.status === 'sent' ? 'success' : notice.status === 'failed' ? 'danger' : 'neutral'}>
                    {notice.status}
                  </StatusPill>
                  {notice.error && <span className="meta"> {notice.error}</span>}
                </td>
                <td>{when(notice.sent_at ?? notice.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Exams({ exams }) {
  return (
    <section className="drawer-section">
      <SectionLabel>Exams</SectionLabel>
      {exams.length === 0 ? (
        <p className="meta">No exams yet.</p>
      ) : (
        exams.map((exam) => (
          <div key={exam.exam_id} className="drawer-exam">
            <p>
              <strong>{when(exam.start_time)}</strong> — {exam.result}
              {exam.first_detected_at && <span className="meta"> (arrived {onlyTime(exam.first_detected_at)})</span>}
            </p>
            {exam.events.length > 0 && (
              <EventTable
                label="Flagged for review in this exam"
                examId={exam.exam_id}
                events={exam.events}
              />
            )}
          </div>
        ))
      )}
    </section>
  );
}

function Overrides({ overrides }) {
  return (
    <section className="drawer-section">
      <SectionLabel>Manual changes</SectionLabel>
      {overrides.length === 0 ? (
        <p className="meta">Nothing was changed by hand.</p>
      ) : (
        <table aria-label="Manual changes" className="dt-table">
          <thead>
            <tr>
              <th scope="col">When</th>
              <th scope="col">What</th>
              <th scope="col">By</th>
              <th scope="col">Reason</th>
            </tr>
          </thead>
          <tbody>
            {overrides.map((entry) => (
              <tr key={entry.id}>
                <td>{when(entry.timestamp)}</td>
                <td>
                  {entry.action_type.replaceAll('_', ' ')}
                  {entry.new && (
                    <span className="meta">
                      {' '}
                      {entry.previous ?? 'none'} → {entry.new}
                    </span>
                  )}
                </td>
                <td>{entry.performed_by_name ?? entry.performed_by_role}</td>
                <td>{entry.reason ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
