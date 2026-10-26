import { Card, ErrorMessage, SectionLabel } from '../../../shared/components/Pieces.jsx';
import { useSections } from '../services/reporting.service.js';

/** Semester → Course → Section, and a date range. Every change goes straight into the URL. */
export default function FilterBar({ index, filters, onChange }) {
  const semesters = index.data?.semesters ?? [];
  // Until the URL holds a choice, show the first semester and its first course: the workspace
  // writes that same default into the URL straight away.
  const semester = semesters.find((s) => s.semester.id === filters.semester) ?? semesters[0];
  const courses = semester?.courses ?? [];
  const course = courses.find((c) => c.id === filters.course) ?? courses[0];
  const sections = useSections(filters);

  return (
    <Card>
      <SectionLabel>Semester, course and section</SectionLabel>
      <ErrorMessage error={index.error ?? sections.error} />
      <div className="row ws-filters">
        <label>
          Semester
          <select
            aria-label="Semester"
            value={semester?.semester.id ?? ''}
            onChange={(event) => onChange({ semester: event.target.value })}
          >
            {semesters.map((entry) => (
              <option key={entry.semester.id} value={entry.semester.id}>
                {entry.semester.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Course
          <select
            aria-label="Course"
            value={course?.id ?? ''}
            onChange={(event) => onChange({ course: event.target.value })}
          >
            {courses.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {entry.course_code} — {entry.course_name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Section
          <select
            aria-label="Section"
            value={filters.section}
            onChange={(event) => onChange({ section: event.target.value })}
          >
            <option value="">All sections</option>
            {(sections.data?.sections ?? []).map((section) => (
              <option key={section.id} value={section.id}>
                {section.section_name}
              </option>
            ))}
          </select>
        </label>
        <label>
          From
          <input
            type="date"
            aria-label="From"
            value={filters.from}
            onChange={(event) => onChange({ from: event.target.value }, { replace: true })}
          />
        </label>
        <label>
          To
          <input
            type="date"
            aria-label="To"
            value={filters.to}
            onChange={(event) => onChange({ to: event.target.value }, { replace: true })}
          />
        </label>
        {(filters.from || filters.to) && (
          <button type="button" onClick={() => onChange({ from: '', to: '' })}>
            Clear dates
          </button>
        )}
      </div>
      {semesters.length === 0 && !index.isPending && (
        <p className="meta">You do not teach any sections yet, so there is nothing to report on.</p>
      )}
      {(filters.from || filters.to) && (
        <p className="meta">
          The dates narrow which sessions and exams are listed. Absence totals and threshold
          statuses are always the whole semester&apos;s — the figures the absence automation used.
        </p>
      )}
    </Card>
  );
}
