import { useId } from 'react';

import { Card, ErrorMessage, Loading, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { useSections } from '../services/reporting.service.js';

export default function FilterBar({ index, filters, dateProblem, onChange }) {
  const errorId = useId();
  const semesters = index.data?.semesters ?? [];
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
            aria-invalid={dateProblem ? true : undefined}
            aria-describedby={dateProblem ? errorId : undefined}
            value={filters.from}
            onChange={(event) => onChange({ from: event.target.value }, { replace: true })}
          />
        </label>
        <label>
          To
          <input
            type="date"
            aria-label="To"
            aria-invalid={dateProblem ? true : undefined}
            aria-describedby={dateProblem ? errorId : undefined}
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
      {dateProblem && <p id={errorId} role="alert" className="error">{dateProblem}</p>}
      {index.isPending && <Loading>Loading report filters…</Loading>}
      {semesters.length === 0 && index.isSuccess && (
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
