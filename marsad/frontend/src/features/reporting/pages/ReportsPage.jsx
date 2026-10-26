import { useAuth } from '../../../shared/auth/context.js';
import MyRecord from '../components/MyRecord.jsx';
import ReportsWorkspace from '../components/ReportsWorkspace.jsx';

/**
 * Reports (spec §4.7) — all pulled, never pushed, and every one a live read of the records.
 *
 * Instructors and directors get the report workspace; a student gets their own record and
 * nothing course-wide. The server enforces both: the workspace's endpoints refuse students, and
 * a student's record names nobody else.
 */
export default function Reports() {
  const { me } = useAuth();
  if (me?.role === 'student') return <MyRecord />;
  return <ReportsWorkspace />;
}
