import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { useDebouncedValue } from '../hooks/useDebouncedValue.js';
import { ErrorMessage, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { useEnrollmentStudents } from '../services/enrollment.service.js';
import { StudentSearch } from '../components/StudentSearch.jsx';
import { StudentSelect } from '../components/StudentSelect.jsx';
import { SearchResults } from '../components/SearchResults.jsx';
import { StudentEnrollment } from '../components/StudentEnrollment.jsx';

const SEARCH_DELAY_MS = 300;

export default function Enrollment() {
  const { me } = useAuth();
  const [selected, setSelected] = useState('');
  const [pinned, setPinned] = useState(null);
  const [text, setText] = useState('');
  const [enrollmentFilter, setEnrollmentFilter] = useState('');
  const [sectionId, setSectionId] = useState('');

  const students = useEnrollmentStudents(me?.role === 'director');
  const settled = useDebouncedValue(text.trim(), SEARCH_DELAY_MS);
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

      {
}
      {chosen && <StudentEnrollment key={chosen.student.id} row={chosen} />}
    </main>
  );
}
