import { Card, EmptyState, ErrorMessage, Loading, ScrollRegion, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { useMyRecords } from '../services/reporting.service.js';
import { percent, shortDate, when } from '../utils/present.js';

export default function MyRecord() {
  const records = useMyRecords();

  const data = records.data;
  return (
    <div className="feature-page reports-record">
      <div className="page-intro">
        <h1>My attendance</h1>
        <p className="meta">Your own record. Only sessions your instructor has finalized appear.</p>
      </div>
      <ErrorMessage error={records.error} />
      {records.isPending && <Loading shape="table">Loading your attendance record…</Loading>}

      {data && (
        <>
          <Card>
            <SectionLabel>By course</SectionLabel>
            {!data.courses?.length ? (
              <p className="meta">You are not enrolled in anything yet.</p>
            ) : (
              <ScrollRegion label="My courses" className="dt-scroll">
                <table className="dt-table" aria-label="My courses">
                  <thead>
                    <tr>
                      <th scope="col">Course</th>
                      <th scope="col" className="dt-number">Absences</th>
                      <th scope="col" className="dt-number">Attended</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.courses.map((row) => (
                      <tr key={`${row.course.id}-${row.semester.id}`}>
                        <th scope="row">
                          {row.course.course_code} <div className="meta dt-text">{row.course.course_name}</div>
                        </th>
                        <td className="dt-number">{row.absences}</td>
                        <td className="dt-number">
                          {percent(row.attendance_rate)} <span className="meta">of {row.occasions}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </ScrollRegion>
            )}
          </Card>

          <Card>
            <SectionLabel>Sessions</SectionLabel>
            {!data.sessions?.length ? (
              <EmptyState compact icon="calendar">Nothing finalized yet.</EmptyState>
            ) : (
              <ScrollRegion label="My sessions" className="dt-scroll">
                <table className="dt-table" aria-label="My sessions">
                  <thead>
                    <tr>
                      <th scope="col">Date</th>
                      <th scope="col">Course</th>
                      <th scope="col">Marked</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.sessions.map((row) => (
                      <tr key={row.session_id}>
                        <td>{shortDate(row.session_date, true)}</td>
                        <td>{row.course_code}</td>
                        <td>
                          <StatusPill tone={row.status === 'present' ? 'success' : 'neutral'}>
                            {row.status}
                          </StatusPill>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </ScrollRegion>
            )}
          </Card>

          {data.exams?.length > 0 && (
            <Card>
              <SectionLabel>Exams</SectionLabel>
              <ScrollRegion label="My exams" className="dt-scroll">
                <table className="dt-table" aria-label="My exams">
                  <thead>
                    <tr>
                      <th scope="col">Started</th>
                      <th scope="col">Course</th>
                      <th scope="col">Marked</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.exams.map((row) => (
                      <tr key={row.exam_id}>
                        <td>{when(row.start_time)}</td>
                        <td>{row.course_code}</td>
                        <td>
                          <StatusPill tone={row.status === 'present' ? 'success' : 'neutral'}>
                            {row.status}
                          </StatusPill>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </ScrollRegion>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
