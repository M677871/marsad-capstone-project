import { useId } from 'react';

import { EmptyState, ErrorMessage, Loading, ScrollRegion, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { Modal } from '../../../shared/ui/Modal.jsx';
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

export default function StudentDetail({ filters, studentId, onClose }) {
  const detail = useStudentDetail(filters, studentId);
  const data = detail.data;
  const titleId = useId();

  const title = data ? `${data.student.name} (${data.student.student_number})` : 'Student';
  return (
    <Modal className="drawer reports-drawer" titleId={titleId} onDismiss={onClose}>
      <div className="drawer-head">
        <h2 id={titleId}>{title}</h2>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
      <ErrorMessage error={detail.error} />
      {!data ? (
        !detail.error && <Loading shape="table">Loading student record…</Loading>
      ) : (
        <>
          <Summary data={data} />
          <Timeline timeline={data.timeline} />
          <Automation data={data} />
          <Exams exams={data.exams} />
          <Overrides overrides={data.overrides} />
        </>
      )}
    </Modal>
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
        <EmptyState compact icon="calendar">No sessions yet.</EmptyState>
      ) : (
        <ScrollRegion label="Attendance timeline" className="dt-scroll">
          <table aria-label="Attendance timeline" className="dt-table">
            <thead>
              <tr>
                <th scope="col">Session</th>
                <th scope="col">Status</th>
                <th scope="col">Recorded</th>
                <th scope="col" className="dt-number">Confidence</th>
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
                      <span className="dt-indicator">
                        <span className={`mcell ${view.kind}`} aria-hidden="true">{view.symbol}</span>
                        {view.text}
                      </span>
                    </td>
                    <td>{cell ? onlyTime(cell.timestamp) : '—'}</td>
                    <td className="dt-number">{cell?.confidence != null ? `${Math.round(cell.confidence * 100)}%` : '—'}</td>
                    <td><div className="dt-text">{markedBy(cell)}</div></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollRegion>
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
        <ScrollRegion label="Drop decisions" className="dt-scroll">
          <table aria-label="Drop decisions" className="dt-table">
            <thead>
              <tr>
                <th scope="col">Asked</th>
                <th scope="col" className="dt-number">At absences</th>
                <th scope="col">Decision</th>
                <th scope="col">Decided</th>
              </tr>
            </thead>
            <tbody>
              {prompts.map((prompt) => (
                <tr key={prompt.id}>
                  <td>{when(prompt.created_at)}</td>
                  <td className="dt-number">{prompt.absence_count}</td>
                  <td>
                    {PROMPT_LABEL[prompt.status] ?? prompt.status}
                    {prompt.last_error && <div className="meta dt-text">{prompt.last_error}</div>}
                  </td>
                  <td>
                    {prompt.decided_at ? when(prompt.decided_at) : '—'}
                    {prompt.decided_by_name && <div className="meta dt-text">by {prompt.decided_by_name}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
      <SectionLabel>Notices</SectionLabel>
      {notifications.length === 0 ? (
        <p className="meta">No notice has been sent about this student.</p>
      ) : (
        <ScrollRegion label="Notices" className="dt-scroll">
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
                    {notice.error && <div className="meta dt-text">{notice.error}</div>}
                  </td>
                  <td>{when(notice.sent_at ?? notice.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </section>
  );
}

function Exams({ exams }) {
  return (
    <section className="drawer-section">
      <SectionLabel>Exams</SectionLabel>
      {exams.length === 0 ? (
        <EmptyState compact icon="inbox">No exams yet.</EmptyState>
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
        <EmptyState compact icon="success">Nothing was changed by hand.</EmptyState>
      ) : (
        <ScrollRegion label="Manual changes" className="dt-scroll">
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
                  <td><div className="dt-text">
                    {entry.action_type.replaceAll('_', ' ')}
                    {entry.new && (
                      <span className="meta">
                        {' '}
                        {entry.previous ?? 'none'} → {entry.new}
                      </span>
                    )}
                  </div></td>
                  <td><div className="dt-text">{entry.performed_by_name ?? entry.performed_by_role}</div></td>
                  <td><div className="dt-text">{entry.reason ?? '—'}</div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </section>
  );
}
