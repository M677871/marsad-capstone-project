import { useId } from 'react';

import { Card, EmptyState, ErrorMessage, Loading, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { useSections } from '../services/reporting.service.js';

export default function FilterBar({ index, filters, dateProblem, onChange }) {
  const errorId = useId();
  const semesters = index.data?.semesters ?? [];
  const semester = semesters.find((s) => s.semester.id === filters.semester) ?? semesters[0];
  const courses = semester?.courses ?? [];
  const course = courses.find((c) => c.id === filters.course) ?? courses[0];
  // The sections of the course shown here, which is always one of this user's: never of a course
  // the address names that the user cannot see.
  const sections = useSections({ semester: semester?.semester.id, course: course?.id });
  const sectionOptions = sections.data?.sections ?? [];

  const selectSemester = (id) => {
    const firstCourse = semesters.find((entry) => entry.semester.id === id)?.courses[0];
    onChange({ semester: id, course: firstCourse?.id ?? '' });
  };

  return (
    <Card className="ws-filter-card">
      <SectionLabel>Semester, course and section</SectionLabel>
      <ErrorMessage error={index.error ?? sections.error} />
      <div className="ws-filters">
        <label>
          Semester
          <select
            aria-label="Semester"
            title={semester?.semester.name}
            value={semester?.semester.id ?? ''}
            onChange={(event) => selectSemester(event.target.value)}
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
            title={course ? `${course.course_code} — ${course.course_name}` : undefined}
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
            title={sectionOptions.find((section) => section.id === filters.section)?.section_name}
            value={filters.section}
            onChange={(event) => onChange({ section: event.target.value })}
          >
            <option value="">All sections</option>
            {sectionOptions.map((section) => (
              <option key={section.id} value={section.id}>
                {section.section_name}
              </option>
            ))}
          </select>
        </label>
        <div className="ws-dates">
          <label>
            From
            <input
              type="date"
              aria-label="From"
              aria-invalid={dateProblem ? true : undefined}
              aria-describedby={dateProblem ? errorId : undefined}
              data-empty={filters.from ? undefined : true}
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
              data-empty={filters.to ? undefined : true}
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
      </div>
      {dateProblem && <p id={errorId} role="alert" className="error">{dateProblem}</p>}
      {index.isPending && <Loading shape="lines" rows={1}>Loading report filters…</Loading>}
      {semesters.length === 0 && index.isSuccess && (
        <EmptyState compact icon="chart">
          You do not teach any sections yet, so there is nothing to report on.
        </EmptyState>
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
