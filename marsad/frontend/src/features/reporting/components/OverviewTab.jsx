import { useState } from 'react';

import { Card, ErrorMessage, SectionLabel } from '../../../shared/components/Pieces.jsx';
import { useDailyDigest, useOverview, useSemesterSummary } from '../services/reporting.service.js';
import { onlyTime, percent } from '../utils/present.js';

const today = () => new Date().toISOString().slice(0, 10);

/**
 * Summary tiles for the chosen scope, then the spec's two aggregate reports: the semester summary
 * (§4.7 C) and a single day's absences (§4.7 B).
 */
export default function OverviewTab({ filters }) {
  return (
    <>
      <Tiles filters={filters} />
      <SemesterSummary courseId={filters.course} semesterId={filters.semester} />
      <DailyDigest courseId={filters.course} />
    </>
  );
}

function Tiles({ filters }) {
  const overview = useOverview(filters);
  const data = overview.data;
  if (overview.error) return <ErrorMessage error={overview.error} />;
  if (!data) return <p className="meta">Loading…</p>;
  const { thresholds } = data;
  return (
    <section aria-label="Summary" className="ws-tiles">
      <Tile label="Students" figure={data.students}>
        {data.dropped_students > 0 ? `${data.dropped_students} dropped` : 'enrolled'}
      </Tile>
      <Tile label="Sessions held" figure={data.sessions_finalized}>
        {data.sessions_unfinalized > 0
          ? `${data.sessions_unfinalized} not finalized yet`
          : 'all finalized'}
      </Tile>
      <Tile label="Attendance" figure={percent(data.attendance_rate)}>
        of {data.records_settled} settled records
      </Tile>
      <Tile label="At or above warning" figure={data.at_or_above_warning} tone={data.at_or_above_warning ? 'warning' : ''}>
        {thresholds.warning} {thresholds.warning === 1 ? 'absence' : 'absences'}
      </Tile>
      <Tile label="At or above drop" figure={data.at_or_above_drop} tone={data.at_or_above_drop ? 'danger' : ''}>
        {thresholds.drop} {thresholds.drop === 1 ? 'absence' : 'absences'}
      </Tile>
      <Tile label="Drop decisions pending" figure={data.pending_drop_decisions}>
        {data.failed_drop_decisions > 0 ? `${data.failed_drop_decisions} failed in the SIS` : 'awaiting you'}
      </Tile>
      <Tile label="Exam flags to review" figure={data.events_awaiting_review}>
        flagged for review
      </Tile>
      <p className="meta ws-tiles-note">
        Thresholds: warning at {thresholds.warning}, drop at {thresholds.drop}
        {thresholds.is_default ? ' (the defaults — nobody has set them for this course)' : ''}. Counts
        against them are the official absence totals for the whole semester.
      </p>
    </section>
  );
}

function Tile({ label, figure, tone = '', children }) {
  return (
    <div className={`card tile ${tone}`.trim()}>
      <p className="section-label">{label}</p>
      <p className="figure">{figure}</p>
      <p className="meta">{children}</p>
    </div>
  );
}

function SemesterSummary({ courseId, semesterId }) {
  const summary = useSemesterSummary(courseId, semesterId);

  const rows = summary.data?.rows ?? [];
  return (
    <Card>
      <SectionLabel>Absences this semester</SectionLabel>
      <ErrorMessage error={summary.error} />
      {rows.length === 0 ? (
        <p className="meta">
          {summary.isPending
            ? 'Loading…'
            : `No absences recorded yet for any of the ${summary.data?.students_considered ?? 0} students on this course.`}
        </p>
      ) : (
        <table aria-label="Absences this semester" className="dt-table">
          <thead>
            <tr>
              <th scope="col">Student</th>
              <th scope="col">Number</th>
              <th scope="col">Absences</th>
              <th scope="col">Attended</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.student_id}>
                <td>{row.name}</td>
                <td>{row.student_number}</td>
                <td>{row.absences}</td>
                <td>
                  {percent(row.attendance_rate)}{' '}
                  <span className="meta">of {row.occasions}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="meta">
        Only students with at least one absence appear. The count is the same one the absence
        automation uses to decide on a warning letter.
      </p>
    </Card>
  );
}

function DailyDigest({ courseId }) {
  const [day, setDay] = useState(today);
  const digest = useDailyDigest(courseId, day);

  const absences = digest.data?.absences ?? [];
  const pending = digest.data?.sessions_awaiting_finalization ?? 0;

  return (
    <Card>
      <SectionLabel>A single day</SectionLabel>
      <label>
        Date
        <input
          type="date"
          aria-label="Date"
          value={day}
          onChange={(event) => setDay(event.target.value)}
        />
      </label>
      <ErrorMessage error={digest.error} />

      {pending > 0 && (
        <p role="alert" className="error">
          {pending} {pending === 1 ? 'session' : 'sessions'} that day {pending === 1 ? 'has' : 'have'}{' '}
          not been finalized, so {pending === 1 ? 'its' : 'their'} absences do not exist yet. This
          list is incomplete until you finalize.
        </p>
      )}

      {absences.length === 0 ? (
        <p className="meta">
          {digest.isPending
            ? 'Loading…'
            : digest.data?.sessions_finalized
              ? 'Nobody was absent that day.'
              : 'No finalized sessions that day.'}
        </p>
      ) : (
        <table aria-label="Absent that day" className="dt-table">
          <thead>
            <tr>
              <th scope="col">Student</th>
              <th scope="col">Number</th>
              <th scope="col">Session</th>
            </tr>
          </thead>
          <tbody>
            {absences.map((row) => (
              <tr key={`${row.student_id}-${row.session_id}`}>
                <td>{row.name}</td>
                <td>{row.student_number}</td>
                <td>{onlyTime(row.start_time)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
