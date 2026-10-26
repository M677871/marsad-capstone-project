import { useState } from 'react';

import { useVisibleSections } from '../../../shared/api/sections.js';
import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, SectionLabel } from '../../../shared/components/Pieces.jsx';
import { CourseAutomationForm } from '../components/CourseAutomationForm.jsx';

/**
 * Per-course absence automation (spec §4.6). Director only: these numbers decide who receives a
 * warning letter and who an instructor is asked to drop, so they are not an instructor's to set
 * for their own course.
 *
 * The page states the consequence of each number in words, because "6" on its own does not tell
 * anyone that it is the point at which a person is asked whether to remove a student from a
 * course.
 */
export default function CourseSettings() {
  const { me } = useAuth();
  const [selected, setSelected] = useState('');

  const sections = useVisibleSections(me?.role === 'director');

  if (me && me.role !== 'director') {
    return (
      <main className="content">
        <h1>Absence automation</h1>
        <p>Only a director can change these thresholds.</p>
      </main>
    );
  }

  // One entry per course, not per section: the thresholds are a course-level policy.
  const courses = [];
  for (const section of sections.data ?? []) {
    if (!courses.some((course) => course.id === section.course.id)) courses.push(section.course);
  }

  return (
    <main className="content">
      <h1>Absence automation</h1>
      <p className="meta">
        These thresholds drive the warning letters and drop prompts for a course. They apply to
        every section of it.
      </p>
      <ErrorMessage error={sections.error} />

      <SectionLabel>Course</SectionLabel>
      <select
        aria-label="Course"
        value={selected}
        onChange={(event) => setSelected(event.target.value)}
      >
        <option value="">Select a course…</option>
        {courses.map((course) => (
          <option key={course.id} value={course.id}>
            {course.course_code} — {course.course_name}
          </option>
        ))}
      </select>

      {selected && <CourseAutomationForm key={selected} courseId={selected} />}
    </main>
  );
}
