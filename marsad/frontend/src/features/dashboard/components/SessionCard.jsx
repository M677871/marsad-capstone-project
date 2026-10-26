import { Card, StatusPill } from '../../../shared/components/Pieces.jsx';

export function SessionCard({ session }) {
  const sections = session.sections.map((s) => s.section_name).join(', ');
  return (
    <Card>
      <StatusPill tone={session.state === 'in_progress' ? 'success' : 'neutral'}>
        {session.state === 'in_progress' ? 'In progress' : 'Upcoming'}
      </StatusPill>
      <h3>
        {session.course.course_code} — {session.course.course_name}
      </h3>
      <p className="meta">
        {session.start_time}–{session.end_time}
        {' · '}
        {session.sections.length > 1 ? `Sections ${sections}` : `Section ${sections}`}
        {session.rooms.length > 0 && ` · ${session.rooms.join(', ')}`}
        {session.instructor && ` · ${session.instructor.name}`}
        {session.source === 'adhoc' && ' · extra session'}
      </p>
    </Card>
  );
}
