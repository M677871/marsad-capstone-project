import { useState } from 'react';

import { useVisibleSections } from '../../../shared/api/sections.js';
import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { CourseAutomationForm } from '../components/CourseAutomationForm.jsx';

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
