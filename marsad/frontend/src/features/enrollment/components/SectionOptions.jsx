import { useEnrollmentSections } from '../services/enrollment.service.js';

export function SectionOptions() {
  const sections = useEnrollmentSections(true);
  return (sections.data ?? []).map((section) => (
    <option key={section.id} value={section.id}>
      {section.course.course_code} {section.section_name}
    </option>
  ));
}
