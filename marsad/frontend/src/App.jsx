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
import { HelpPage as Help } from './features/help/index.js';
import Home from './features/auth/Home.jsx';
import NotFound from './shared/layout/NotFound.jsx';
import { ReportsPage as Reports } from './features/reporting/index.js';
import { AdminConsolePage as AdminConsole } from './features/admin/index.js';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      {/* Old sign-in addresses (the SIS redirect, the admin form) land on the one form. */}
      <Route path="/auth/callback" element={<Navigate to="/" replace />} />
      {/* Outside the shell: a paired room camera has no session and needs no navigation. */}
      <Route path="/camera" element={<CameraStation />} />
      <Route path="/admin/login" element={<Navigate to="/" replace />} />
      <Route path="/admin" element={<AdminConsole />} />

      {/* University-facing app: header with the live logo and the five nav items, plus footer */}
      <Route element={<Shell />}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/attendance" element={<Attendance />} />
        <Route path="/enrollment" element={<Enrollment />} />
        <Route path="/course-settings" element={<CourseSettings />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/proctoring" element={<Proctoring />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/help" element={<Help />} />
        <Route path="/home" element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
