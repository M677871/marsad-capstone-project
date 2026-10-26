import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { useDebouncedValue } from '../hooks/useDebouncedValue.js';
import { ErrorMessage, SectionLabel } from '../../../shared/components/Pieces.jsx';
import { useEnrollmentStudents } from '../services/enrollment.service.js';
import { StudentSearch } from '../components/StudentSearch.jsx';
import { StudentSelect } from '../components/StudentSelect.jsx';
import { SearchResults } from '../components/SearchResults.jsx';
import { StudentEnrollment } from '../components/StudentEnrollment.jsx';

/** How long the search box waits after the last key before it searches. */
const SEARCH_DELAY_MS = 300;

/**
 * Biometric enrollment (spec §4.3). Director only, and native to Mrsad: the SIS never sees any
 * of this.
 *
 * The photos exist as blobs in this tab and in the request body. The API holds them in memory,
 * derives one 512-d vector per photo, and drops the bytes; nothing stores an image. The page
 * says so, because a director pointing a camera at a student deserves to know what is kept.
 *
 * A search box above the student list narrows it on the server (name, number, email, phone,
 * course code). With nothing typed and no filter set, the page is exactly as before: the whole
 * list from `GET /api/students`.
 */
export default function Enrollment() {
  const { me } = useAuth();
  const [selected, setSelected] = useState('');
  // The last student chosen, kept while a new search no longer lists them, so a half-taken set
  // of photos is never lost to typing in the search box.
  const [pinned, setPinned] = useState(null);
  const [text, setText] = useState('');
  const [enrollmentFilter, setEnrollmentFilter] = useState('');
  const [sectionId, setSectionId] = useState('');

  const students = useEnrollmentStudents(me?.role === 'director');
  const settled = useDebouncedValue(text.trim(), SEARCH_DELAY_MS);
  // Typing waits for a pause; clearing the box takes effect at once.
  const q = text.trim() ? settled : '';
  const searching = Boolean(q || enrollmentFilter || sectionId);

  if (me && me.role !== 'director') {
    return (
      <main className="content">
        <h1>Face enrollment</h1>
        <p>Only a director can enroll students.</p>
      </main>
    );
  }

  // The whole list holds every active student, so it is the freshest copy of the chosen one.
  const chosen =
    students.data?.students.find((row) => row.student.id === selected) ??
    (pinned?.student.id === selected ? pinned : undefined);
  const choose = (row) => {
    setSelected(row?.student.id ?? '');
    setPinned(row ?? null);
  };

  return (
    <main className="content">
      <h1>Face enrollment</h1>
      <p className="meta">
        Photos are used to compute a face signature and are then discarded. Mrsad stores the
        signature, never the image, and none of this is sent to the SIS.
      </p>

      <ErrorMessage error={students.error} />

      {students.data?.stale_students > 0 && (
        <p role="alert" className="error">
          {students.data.stale_students} student
          {students.data.stale_students === 1 ? ' was' : 's were'} enrolled with a different face
          model and cannot be recognised until enrolled again. Their existing photos are ignored,
          not wrong — pick each of them below and re-enroll.
        </p>
      )}

      <SectionLabel>Student</SectionLabel>
      <StudentSearch
        text={text}
        onText={setText}
        enrollment={enrollmentFilter}
        onEnrollment={setEnrollmentFilter}
        sectionId={sectionId}
        onSection={setSectionId}
      />
      {searching ? (
        <SearchResults
          filters={{ q, enrollment: enrollmentFilter, sectionId }}
          selected={selected}
          pinned={pinned}
          onChoose={choose}
        />
      ) : (
        <StudentSelect
          rows={students.data?.students ?? []}
          selected={selected}
          pinned={pinned}
          onChoose={choose}
        />
      )}

      {/* Keyed by student: switching student unmounts this panel, so captures of one person can
          never be submitted for another. */}
      {chosen && <StudentEnrollment key={chosen.student.id} row={chosen} />}
    </main>
  );
}
