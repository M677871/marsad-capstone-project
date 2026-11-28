import { Navigate, Route, Routes } from 'react-router';

import { Shell } from './shared/layout/Shell.jsx';
import { AttendancePage as Attendance } from './features/attendance/index.js';
import {
  CameraStationPage as CameraStation,
  ProctoringPage as Proctoring,
} from './features/proctoring/index.js';
import { DashboardPage as Dashboard } from './features/dashboard/index.js';
import {
  CourseSettingsPage as CourseSettings,
  NotificationsPage as Notifications,
} from './features/automation/index.js';
import { EnrollmentPage as Enrollment } from './features/enrollment/index.js';
import {
  ContactPage as Contact,
  HelpPage as Help,
  PrivacyPage as Privacy,
} from './features/help/index.js';
import Home from './features/auth/Home.jsx';
import NotFound from './shared/layout/NotFound.jsx';
import {
  ExamReportPage as ExamReport,
  ReportsPage as Reports,
  SessionReportPage as SessionReport,
} from './features/reporting/index.js';
import {
  AdminConsolePage as AdminConsole,
  AdminSettingsPage as AdminSettings,
  AdminShell,
} from './features/admin/index.js';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/auth/callback" element={<Navigate to="/" replace />} />
      <Route path="/camera" element={<CameraStation />} />
      <Route path="/admin/login" element={<Navigate to="/" replace />} />
      <Route path="/admin" element={<AdminShell />}>
        <Route index element={<AdminConsole />} />
        <Route path="settings" element={<AdminSettings />} />
      </Route>

      <Route element={<Shell />}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/attendance" element={<Attendance />} />
        <Route path="/enrollment" element={<Enrollment />} />
        <Route path="/course-settings" element={<CourseSettings />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/proctoring" element={<Proctoring />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/reports/exams/:examId" element={<ExamReport />} />
        <Route path="/reports/sessions/:sessionId" element={<SessionReport />} />
        <Route path="/help" element={<Help />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/contact" element={<Contact />} />
        <Route path="/home" element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
