import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import { ReportClip } from '../../proctoring/components/ReportClip.jsx';
import { useReviewFlag } from '../../proctoring/services/clips.service.js';
import DataTable from './DataTable.jsx';
import { EventTable } from './EventTable.jsx';
import { downloadExport, useExamStudents } from '../services/reporting.service.js';
import { eventConfidence, eventLabel, when } from '../utils/present.js';
import { exportQuery, initialTable } from '../utils/table.js';

const GROUPS = [
  ['all', 'All'],
  ['present', 'Present'],
  ['absent', 'Absent'],
  ['flagged', 'Flagged for Review'],
];

/**
 * The post-exam report (spec §4.7 A). By default it reads as the spec's three lists — Present,
 * Absent, Flagged for Review — each its own server-paged table; "All students" turns it into one
 * table of the whole register, filterable by those groups, with each student's events expandable.
 * A flag is always something to look at, never a conclusion.
 */
export default function ExamReport({ examId, filters, onClose }) {
  const [view, setView] = useState('groups');
  const header = useExamStudents(examId, { ...initialTable(), pageSize: 1 }, {
    ...(filters.section ? { section_id: filters.section } : {}),
  });
  const exam = header.data?.exam;
  const groups = header.data?.groups;

  return (
    <div className="card exam-report">
      <div className="row">
        <SectionLabel>Exam report</SectionLabel>
        <span className="meta">{exam ? when(exam.start_time) : ''}</span>
        <span className="spacer" />
        <div className="segmented" role="group" aria-label="Report layout">
          <button type="button" aria-pressed={view === 'groups'} onClick={() => setView('groups')}>
            By group
          </button>
          <button type="button" aria-pressed={view === 'table'} onClick={() => setView('table')}>
            All students
          </button>
        </div>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
      <ErrorMessage error={header.error} />
      {!header.data ? (
        !header.error && <p className="meta">Loading…</p>
      ) : (
        <>
          {exam.provisional && (
            <p role="alert" className="error">
              This exam has not ended yet, so the register is not settled. These lists will still
              change.
            </p>
          )}
          <p className="meta">
            Sections {exam.section_names.join(', ')} · {groups.present} present · {groups.absent}{' '}
            absent · {groups.flagged} flagged for review
            {exam.pending ? ` · ${exam.pending} not settled` : ''}
          </p>

          {view === 'groups' ? (
            <Groups examId={examId} filters={filters} groups={groups} />
          ) : (
            <Register examId={examId} filters={filters} />
          )}

          <p className="meta">
            A flag is something to look at, not a conclusion. Watch its clip, then confirm or
            dismiss it here or on the Proctoring page, where an ended exam stays listed until every
            flag is reviewed.
          </p>

          {header.data.unattributed.length > 0 && (
            <>
              <SectionLabel>Not tied to a seat ({header.data.unattributed.length})</SectionLabel>
              <table aria-label="Not tied to a seat" className="dt-table">
                <thead>
                  <tr>
                    <th scope="col">What was seen</th>
                    <th scope="col">Camera</th>
                    <th scope="col">When</th>
                    <th scope="col">Clip</th>
                  </tr>
                </thead>
                <tbody>
                  {header.data.unattributed.map((event) => (
                    <tr key={event.id}>
                      <td>{eventLabel(event.event_type)}</td>
                      <td>{event.camera_label ?? event.camera_id}</td>
                      <td>{when(event.timestamp)}</td>
                      <td>
                        <ReviewableClip examId={examId} event={event} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="meta">
                The camera saw these but could not place them in a seat, so they name no student.
              </p>
            </>
          )}
        </>
      )}
    </div>
  );
}

const sectionParam = (filters) => (filters.section ? { section_id: filters.section } : {});

function useGroupTable(examId, filters, group) {
  const [state, setState] = useState(() => initialTable());
  const result = useExamStudents(examId, state, { group, ...sectionParam(filters) });
  return { state, setState, result };
}

function exportFor(token, examId, filters, group, state, columns) {
  return (format) =>
    downloadExport(token, `/api/reports/exams/${examId}/export`, {
      ...exportQuery(state, columns),
      group,
      ...sectionParam(filters),
      format,
    });
}

/** The spec's three lists, each its own table. */
function Groups({ examId, filters, groups }) {
  const { token } = useAuth();
  const present = useGroupTable(examId, filters, 'present');
  const absent = useGroupTable(examId, filters, 'absent');
  const flagged = useGroupTable(examId, filters, 'flagged');

  const presentColumns = [
    { key: 'name', label: 'Student', required: true, sortable: true, render: (row) => row.name },
    { key: 'student_number', label: 'Number', sortable: true, render: (row) => row.student_number },
    { key: 'section', label: 'Section', sortable: true, render: (row) => row.section_name },
    { key: 'arrival', label: 'First seen', sortable: true, render: (row) => when(row.arrival) },
    {
      key: 'confidence',
      label: 'Confidence',
      sortable: true,
      render: (row) => (row.confidence != null ? `${Math.round(row.confidence * 100)}%` : '—'),
    },
  ];
  const absentColumns = presentColumns.slice(0, 3);
  const flaggedColumns = [
    { key: 'name', label: 'Student', required: true, sortable: true, render: (row) => row.name },
    { key: 'student_number', label: 'Number', sortable: true, render: (row) => row.student_number },
    { key: 'flag_count', label: 'Flags', sortable: true, render: (row) => row.flag_count },
    {
      key: 'flag_types',
      label: 'What was seen',
      toggleable: false,
      render: (row) => <EventLines examId={examId} events={row.events} />,
    },
  ];

  return (
    <>
      <SectionLabel>Present ({groups.present})</SectionLabel>
      <DataTable
        label="Present at the exam"
        columns={presentColumns}
        rowKey={(row) => row.student_id}
        result={present.result}
        state={present.state}
        onState={present.setState}
        searchLabel="Search present"
        emptyText="Nobody was recognised at this exam."
        onExport={exportFor(token, examId, filters, 'present', present.state, presentColumns)}
      />
      <SectionLabel>Absent ({groups.absent})</SectionLabel>
      <DataTable
        label="Absent from the exam"
        columns={absentColumns}
        rowKey={(row) => row.student_id}
        result={absent.result}
        state={absent.state}
        onState={absent.setState}
        searchLabel="Search absent"
        emptyText="Nobody was absent."
        onExport={exportFor(token, examId, filters, 'absent', absent.state, absentColumns)}
      />
      <SectionLabel>Flagged for review ({groups.flagged})</SectionLabel>
      {groups.flagged === 0 ? (
        <p className="meta">Nothing was flagged during this exam.</p>
      ) : (
        <DataTable
          label="Flagged for review"
          columns={flaggedColumns}
          rowKey={(row) => row.student_id}
          result={flagged.result}
          state={flagged.state}
          onState={flagged.setState}
          searchLabel="Search flagged"
          emptyText="Nothing was flagged during this exam."
          onExport={exportFor(token, examId, filters, 'flagged', flagged.state, flaggedColumns)}
        />
      )}
    </>
  );
}

/** Each event as the spec words it: what was seen, when, how confident, and its review status —
 * and its evidence clip, with the decision beside the video. */
function EventLines({ examId, events }) {
  return (
    <ul className="event-lines">
      {events.map((event) => (
        <li key={event.id}>
          <span>{eventLabel(event.event_type)}</span>
          <span className="meta">
            {when(event.timestamp)} · {eventConfidence(event)}
          </span>
          <StatusPill tone={event.review_status === 'unreviewed' ? 'neutral' : 'success'}>
            {event.review_status}
          </StatusPill>
          <ReviewableClip examId={examId} event={event} />
        </li>
      ))}
    </ul>
  );
}

/** The clip of one flag in this report, and the decision beside it for those who make it. */
function ReviewableClip({ examId, event }) {
  const { me } = useAuth();
  const review = useReviewFlag(examId);
  return (
    <ReportClip
      examId={examId}
      event={event}
      canDecide={me?.role === 'instructor' || me?.role === 'director'}
      pending={review.isPending}
      onDecide={(decision) => review.mutate({ eventId: event.id, decision })}
    />
  );
}

/** The whole register as one table, filterable by group, events expandable per student. */
function Register({ examId, filters }) {
  const { token } = useAuth();
  const [group, setGroup] = useState('all');
  const [state, setState] = useState(() => initialTable());
  const result = useExamStudents(examId, state, { group, ...sectionParam(filters) });

  const columns = [
    { key: 'name', label: 'Student', required: true, sortable: true, render: (row) => row.name },
    { key: 'student_number', label: 'Number', sortable: true, render: (row) => row.student_number },
    { key: 'section', label: 'Section', sortable: true, render: (row) => row.section_name },
    {
      key: 'result',
      label: 'Result',
      sortable: true,
      render: (row) => (
        <StatusPill tone={row.result === 'present' ? 'success' : row.result === 'absent' ? 'danger' : 'neutral'}>
          {row.result}
        </StatusPill>
      ),
    },
    { key: 'arrival', label: 'Arrived', sortable: true, render: (row) => when(row.arrival) },
    { key: 'seat_zone', label: 'Seat zone', render: (row) => row.seat_zone ?? <span className="meta">not recorded</span> },
    { key: 'cameras', label: 'Cameras', render: (row) => row.cameras.join(', ') || '—' },
    { key: 'flag_count', label: 'Flags', sortable: true, render: (row) => row.flag_count },
    {
      key: 'flag_types',
      label: 'Flag types',
      render: (row) => row.flag_types.map(eventLabel).join(', ') || '—',
    },
    {
      key: 'unreviewed',
      label: 'Review',
      sortable: true,
      render: (row) =>
        row.flag_count ? `${row.unreviewed} unreviewed · ${row.confirmed} confirmed · ${row.dismissed} dismissed` : '—',
    },
  ];

  return (
    <DataTable
      label="Exam register"
      columns={columns}
      rowKey={(row) => row.student_id}
      result={result}
      state={state}
      onState={setState}
      stickyFirst
      searchLabel="Search students"
      emptyText="No students in this group."
      toolbar={
        <div className="segmented" role="group" aria-label="Group">
          {GROUPS.map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={group === key}
              onClick={() => {
                setGroup(key);
                setState((current) => ({ ...current, page: 1 }));
              }}
            >
              {label}
            </button>
          ))}
        </div>
      }
      expandable={(row) =>
        row.events.length ? (
          <EventTable label={`Flagged for review: ${row.name}`} examId={examId} events={row.events} />
        ) : (
          <p className="meta">Nothing was flagged for this student.</p>
        )
      }
      onExport={exportFor(token, examId, filters, group, state, columns)}
    />
  );
}
