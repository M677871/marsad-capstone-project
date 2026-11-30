import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { Icon } from '../../../shared/ui/Icon.jsx';
import {
  AlertCard,
  Card,
  EmptyState,
  ErrorMessage,
  Loading,
  Note,
  ScrollRegion,
  SectionLabel,
  StatusBadge,
  StatusPill,
} from '../../../shared/ui/Pieces.jsx';
import {
  useDailyDigest,
  useOverview,
  useSemesterSummary,
  useSessions,
} from '../services/reporting.service.js';
import { initialTable } from '../utils/table.js';
import { longDate, onlyTime, percent, shiftDay, todayIn } from '../utils/present.js';
import { standingOf } from '../utils/standing.js';
import { AbsenceBars } from './AbsenceBars.jsx';
import { SessionTrend } from './SessionTrend.jsx';
import { StandingBar } from './StandingBar.jsx';

const ALL_SESSIONS = initialTable({ sort: 'start_time', dir: 'asc', pageSize: 200 });

export default function OverviewTab({ filters }) {
  const overview = useOverview(filters);
  return (
    <>
      <Summary overview={overview} />
      <div className="ws-chart-grid">
        <AttendanceTrend filters={filters} average={overview.data?.attendance_rate} />
        <Standing overview={overview} />
      </div>
      <SemesterSummary
        courseId={filters.course}
        semesterId={filters.semester}
        thresholds={overview.data?.thresholds}
      />
      <DailyDigest courseId={filters.course} />
    </>
  );
}

function Summary({ overview }) {
  const data = overview.data;
  if (overview.error) return <ErrorMessage error={overview.error} />;
  if (!data) {
    return (
      <div className="ws-summary">
        <Loading shape="tiles">Loading the report summary…</Loading>
      </div>
    );
  }
  const { thresholds } = data;
  return (
    <section aria-label="Summary" className="ws-summary">
      <div className="ws-tiles">
        <Tile label="Attendance" figure={percent(data.attendance_rate)} hero>
          of {data.records_settled} settled records
        </Tile>
        <Tile
          label="Students"
          figure={data.students}
          tone={data.at_or_above_drop > 0 ? 'accent-danger' : data.at_or_above_warning > 0 ? 'accent-warning' : ''}
          badges={
            <>
              {data.dropped_students > 0 && (
                <StatusBadge severity="critical">{data.dropped_students} dropped</StatusBadge>
              )}
              {data.at_or_above_drop > 0 ? (
                <StatusBadge severity="critical">{data.at_or_above_drop} at the drop threshold</StatusBadge>
              ) : (
                data.at_or_above_warning > 0 && (
                  <StatusBadge severity="warning">{data.at_or_above_warning} past the warning</StatusBadge>
                )
              )}
            </>
          }
        >
          enrolled
        </Tile>
        <Tile
          label="Sessions held"
          figure={data.sessions_finalized}
          badges={
            data.sessions_unfinalized > 0 && (
              <StatusBadge severity="warning">{data.sessions_unfinalized} not finalized yet</StatusBadge>
            )
          }
        >
          {data.sessions_unfinalized > 0 ? 'finalized' : 'all finalized'}
        </Tile>
        <Tile
          label="Exam flags to review"
          figure={data.events_awaiting_review}
          tone={data.events_awaiting_review ? 'warning' : ''}
        >
          {data.events_awaiting_review ? 'waiting for your review' : 'all reviewed'}
        </Tile>
      </div>
      <Note className="ws-tiles-note">
        <strong>Thresholds:</strong> warning at {thresholds.warning}, drop at {thresholds.drop}
        {thresholds.is_default ? ' (the defaults — nobody has set them for this course)' : ''}. Counts
        against them are the official absence totals for the whole semester.
      </Note>
    </section>
  );
}

function Tile({ label, figure, tone = '', hero = false, badges = null, children }) {
  return (
    <div className={`card tile ${tone} ${hero ? 'hero' : ''}`.replace(/\s+/g, ' ').trim()}>
      <p className="section-label">{label}</p>
      <p className="figure">{figure}</p>
      <p className="meta">{children}</p>
      {badges && <div className="tile-badges">{badges}</div>}
    </div>
  );
}

function Standing({ overview }) {
  const data = overview.data;
  return (
    <Card className="chart-card">
      <SectionLabel>Absence standing</SectionLabel>
      <p className="chart-subtitle">Where each enrolled student stands against the thresholds.</p>
      {data ? (
        <>
          <StandingBar
            students={data.students}
            atWarning={data.at_or_above_warning}
            atDrop={data.at_or_above_drop}
          />
          <p className="meta chart-footnote">
            <strong>{data.pending_drop_decisions}</strong> drop{' '}
            {data.pending_drop_decisions === 1 ? 'decision' : 'decisions'} pending
            {data.failed_drop_decisions > 0 && `, ${data.failed_drop_decisions} failed in the SIS`}
          </p>
        </>
      ) : overview.isPending ? <Loading shape="chart">Loading absence standing…</Loading> : null}
    </Card>
  );
}

function AttendanceTrend({ filters, average }) {
  const sessions = useSessions(filters, ALL_SESSIONS);
  const rows = sessions.data?.rows ?? [];
  const finalized = rows
    .filter((row) => row.session.finalized && row.present + row.absent > 0)
    .map((row) => ({
      id: row.session.session_id,
      date: row.session.session_date,
      start: row.session.start_time,
      present: row.present,
      absent: row.absent,
      rate: row.present / (row.present + row.absent),
    }))
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  const drafts = rows.length - rows.filter((row) => row.session.finalized).length;

  return (
    <Card className="chart-card">
      <SectionLabel>Attendance per session</SectionLabel>
      <p className="chart-subtitle">Share of the roster present at each finalized session.</p>
      <ErrorMessage error={sessions.error} />
      {sessions.isPending && <Loading shape="chart">Loading attendance sessions…</Loading>}
      {sessions.data && <SessionTrend sessions={finalized} average={average} />}
      {drafts > 0 && (
        <p className="meta chart-footnote">
          {drafts} {drafts === 1 ? 'session is' : 'sessions are'} not finalized yet and not shown.
        </p>
      )}
    </Card>
  );
}

function SemesterSummary({ courseId, semesterId, thresholds }) {
  const summary = useSemesterSummary(courseId, semesterId);
  const [view, setView] = useState('chart');

  const rows = summary.data?.rows ?? [];
  return (
    <Card className="chart-card">
      <div className="chart-head">
        <div>
          <SectionLabel>Absences this semester</SectionLabel>
          <p className="chart-subtitle">
            Students with at least one absence, against the warning and drop thresholds.
          </p>
        </div>
        {rows.length > 0 && (
          <div className="view-toggle" role="group" aria-label="Show absences as">
            <button
              type="button"
              aria-pressed={view === 'chart'}
              onClick={() => setView('chart')}
            >
              Chart
            </button>
            <button
              type="button"
              aria-pressed={view === 'table'}
              onClick={() => setView('table')}
            >
              Table
            </button>
          </div>
        )}
      </div>
      <ErrorMessage error={summary.error} />
      {summary.isPending ? (
        <Loading shape="chart">Loading semester absences…</Loading>
      ) : summary.data && rows.length === 0 ? (
        <EmptyState compact icon="success">
          No absences recorded yet for any of the {summary.data.students_considered ?? 0} students on this course.
        </EmptyState>
      ) : rows.length === 0 ? null : view === 'chart' ? (
        <AbsenceBars rows={rows} thresholds={thresholds} />
      ) : (
        <ScrollRegion label="Absences this semester" className="dt-scroll">
          <table aria-label="Absences this semester" className="dt-table">
            <thead>
              <tr>
                <th scope="col">Student</th>
                <th scope="col">Number</th>
                <th scope="col" className="dt-number">Absences</th>
                {thresholds && <th scope="col">Standing</th>}
                <th scope="col" className="dt-number">Attended</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const standing = standingOf(row.absences, thresholds);
                return (
                  <tr key={row.student_id}>
                    <th scope="row"><div className="dt-name">{row.name}</div></th>
                    <td>{row.student_number}</td>
                    <td className="dt-number">{row.absences}</td>
                    {standing && (
                      <td><StatusPill tone={standing.tone}>{standing.label}</StatusPill></td>
                    )}
                    <td className="dt-number">
                      {percent(row.attendance_rate)}{' '}
                      <span className="meta">of {row.occasions}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollRegion>
      )}
      <p className="meta chart-footnote">
        The count is the same one the absence automation uses to decide on a warning letter.
      </p>
    </Card>
  );
}

function DailyDigest({ courseId }) {
  const { me } = useAuth();
  const today = todayIn(me?.university?.timezone);
  const [day, setDay] = useState(today);
  const digest = useDailyDigest(courseId, day);

  const absences = digest.data?.absences ?? [];
  const pending = digest.data?.sessions_awaiting_finalization ?? 0;
  const finalized = digest.data?.sessions_finalized ?? 0;

  return (
    <Card className="chart-card">
      <div className="chart-head">
        <div>
          <SectionLabel>A single day</SectionLabel>
          <p className="chart-subtitle">Who was absent on the day you pick.</p>
        </div>
        <div className="digest-picker" role="group" aria-label="Choose the day">
          <div className="digest-stepper">
            <button
              type="button"
              className="digest-step"
              aria-label="Previous day"
              disabled={!day}
              onClick={() => setDay(shiftDay(day, -1))}
            >
              <Icon name="chevron-left" size={18} />
            </button>
            <label className="digest-date">
              Date
              <input
                type="date"
                aria-label="Date"
                value={day}
                max={today}
                onChange={(event) => setDay(event.target.value)}
              />
            </label>
            <button
              type="button"
              className="digest-step"
              aria-label="Next day"
              disabled={!day || day >= today}
              onClick={() => setDay(shiftDay(day, 1))}
            >
              <Icon name="chevron-right" size={18} />
            </button>
          </div>
          <button type="button" className="digest-today" disabled={day === today} onClick={() => setDay(today)}>
            Today
          </button>
        </div>
      </div>
      {day && (
        <p className="meta digest-caption">
          <span className="digest-weekday">{longDate(day)}</span>
          {absences.length > 0 && (
            <>
              {' · '}
              {absences.length} {absences.length === 1 ? 'absence' : 'absences'} across {finalized}{' '}
              finalized {finalized === 1 ? 'session' : 'sessions'}
            </>
          )}
        </p>
      )}
      <ErrorMessage error={digest.error} />

      {pending > 0 && (
        <AlertCard severity="warning" role="alert" title="This day is incomplete">
          {pending} {pending === 1 ? 'session' : 'sessions'} that day {pending === 1 ? 'has' : 'have'}{' '}
          not been finalized, so {pending === 1 ? 'its' : 'their'} absences do not exist yet. This
          list is incomplete until you finalize.
        </AlertCard>
      )}

      {day && digest.isPending ? (
        <Loading shape="table" rows={3}>Loading daily absences…</Loading>
      ) : digest.data && absences.length === 0 ? (
        <EmptyState compact icon={digest.data.sessions_finalized ? 'success' : 'calendar'}>
          {digest.data.sessions_finalized ? 'Nobody was absent that day.' : 'No finalized sessions that day.'}
        </EmptyState>
      ) : absences.length > 0 && (
        <ScrollRegion label="Absent that day" className="dt-scroll">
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
                  <th scope="row"><div className="dt-name">{row.name}</div></th>
                  <td>{row.student_number}</td>
                  <td>{onlyTime(row.start_time)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </Card>
  );
}
