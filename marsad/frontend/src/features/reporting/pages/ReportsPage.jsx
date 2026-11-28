import { useAuth } from '../../../shared/auth/context.js';
import MyRecord from '../components/MyRecord.jsx';
import ReportsWorkspace from '../components/ReportsWorkspace.jsx';
import '../styles/reports.css';

export default function Reports() {
  const { me } = useAuth();
  if (me?.role === 'student') return <MyRecord />;
  return <ReportsWorkspace />;
}
