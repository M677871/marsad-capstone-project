import { useState } from 'react';
import { Navigate } from 'react-router';

import { useVisibleSections } from '../../../shared/api/sections.js';
import { useAuth } from '../../../shared/auth/context.js';
import { Card, ErrorMessage, Loading } from '../../../shared/ui/Pieces.jsx';
import { CourseAutomationForm } from '../components/CourseAutomationForm.jsx';

export default function CourseSettings() {
  const { me } = useAuth();
  const [selected, setSelected] = useState('');

  const sections = useVisibleSections(me?.role === 'director');

  if (me && me.role !== 'director') {
    return (
      <div className="feature-page">
        <h1>Absence automation</h1>
        <p className="notice">Only a director can change these thresholds.</p>
      </div>
    );
  }

  const courses = [];
  for (const section of sections.data ?? []) {
    if (!courses.some((course) => course.id === section.course.id)) courses.push(section.course);
  }

  return (
    <div className="feature-page">
      <div className="page-intro">
        <h1>Absence automation</h1>
        <p className="meta">
          These thresholds drive the warning letters and drop prompts for a course. They apply to
          every section of it.
        </p>
      </div>
      <ErrorMessage error={sections.error} />
      {sections.isLoading && <Loading>Loading courses…</Loading>}
      {sections.isSuccess && courses.length === 0 && (
        <p className="notice">No courses are available to configure.</p>
      )}
      {courses.length > 0 && (
        <Card className="selection-card">
          <label htmlFor="automation-course" className="section-label">Course</label>
          <select
            id="automation-course"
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
        </Card>
      )}
    </div>
  );
}
