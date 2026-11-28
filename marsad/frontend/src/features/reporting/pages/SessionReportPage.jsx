import { useParams } from 'react-router';

import ReportDetailFrame from '../components/ReportDetailFrame.jsx';
import SessionReport from '../components/SessionReport.jsx';
import '../styles/reports.css';

export default function SessionReportPage() {
  const { sessionId } = useParams();
  return (
    <ReportDetailFrame title="Session register">
      <SessionReport sessionId={sessionId} />
    </ReportDetailFrame>
  );
}
