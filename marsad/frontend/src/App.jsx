import { Navigate, Route, Routes } from 'react-router';

import { Shell } from './shared/components/Shell.jsx';
import Attendance from './features/attendance/pages/AttendancePage.jsx';
import AuthCallback from './features/auth/AuthCallback.jsx';
import CameraStation from './features/proctoring/pages/CameraStationPage.jsx';
import Dashboard from './features/dashboard/pages/DashboardPage.jsx';
import CourseSettings from './features/automation/pages/CourseSettingsPage.jsx';
import Enrollment from './features/enrollment/pages/EnrollmentPage.jsx';
import Help from './features/help/pages/HelpPage.jsx';
import Home from './features/auth/Home.jsx';
import NotFound from './shared/components/NotFound.jsx';
import Notifications from './features/automation/pages/NotificationsPage.jsx';
import Proctoring from './features/proctoring/pages/ProctoringPage.jsx';
import Reports from './features/reporting/pages/ReportsPage.jsx';
import AdminConsole from './features/admin/pages/AdminConsolePage.jsx';
import AdminLogin from './features/admin/pages/AdminLoginPage.jsx';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/auth/callback" element={<AuthCallback />} />
      {/* Outside the shell: a paired room camera has no session and needs no navigation. */}
      <Route path="/camera" element={<CameraStation />} />
      <Route path="/admin/login" element={<AdminLogin />} />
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
