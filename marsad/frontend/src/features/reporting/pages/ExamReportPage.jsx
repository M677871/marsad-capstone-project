import { useParams, useSearchParams } from 'react-router';

import ExamReport from '../components/ExamReport.jsx';
import ReportDetailFrame from '../components/ReportDetailFrame.jsx';
import { readFilters } from '../utils/filters.js';
import '../styles/reports.css';

export default function ExamReportPage() {
  const { examId } = useParams();
  const [params] = useSearchParams();
  return (
    <ReportDetailFrame title="Exam report">
      <ExamReport examId={examId} filters={readFilters(params)} />
    </ReportDetailFrame>
  );
}
