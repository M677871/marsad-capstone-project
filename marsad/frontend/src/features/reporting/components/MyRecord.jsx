import { Card, ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import { useMyRecords } from '../services/reporting.service.js';
import { percent, when } from '../utils/present.js';

/**
 * A student's own record (spec §4.1). `/api/me/records` takes no student id, so the only record
 * it can return is the caller's own; the course-wide workspace is never requested.
 */
export default function MyRecord() {
  const records = useMyRecords();

  const data = records.data;
  return (
    <main className="content">
      <h1>My attendance</h1>
      <p className="meta">Your own record. Only sessions your instructor has finalized appear.</p>
      <ErrorMessage error={records.error} />

      <Card>
        <SectionLabel>By course</SectionLabel>
        {!data?.courses?.length ? (
          <p className="meta">{records.isPending ? 'Loading…' : 'You are not enrolled in anything yet.'}</p>
        ) : (
          <table aria-label="My courses">
            <thead>
              <tr>
                <th scope="col">Course</th>
                <th scope="col">Absences</th>
                <th scope="col">Attended</th>
              </tr>
            </thead>
            <tbody>
              {data.courses.map((row) => (
                <tr key={`${row.course.id}-${row.semester.id}`}>
                  <td>
                    {row.course.course_code} <span className="meta">{row.course.course_name}</span>
                  </td>
                  <td>{row.absences}</td>
                  <td>
                    {percent(row.attendance_rate)} <span className="meta">of {row.occasions}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card>
        <SectionLabel>Sessions</SectionLabel>
        {!data?.sessions?.length ? (
          <p className="meta">Nothing finalized yet.</p>
        ) : (
          <table aria-label="My sessions">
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
                  <td>{row.session_date}</td>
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
        )}
      </Card>

      {data?.exams?.length > 0 && (
        <Card>
          <SectionLabel>Exams</SectionLabel>
          <table aria-label="My exams">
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
        </Card>
      )}
    </main>
  );
}
