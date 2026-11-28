import { Navigate, Route, Routes } from 'react-router';

import { Layout } from './components/Layout.jsx';
import { RequireDirector } from './components/RequireDirector.jsx';
import Courses from './pages/Courses.jsx';
import Instructors from './pages/Instructors.jsx';
import Login from './pages/Login.jsx';
import Sections from './pages/Sections.jsx';
import Students from './pages/Students.jsx';
import Universities from './pages/Universities.jsx';

export default function App() {
  return (
    <Routes>
      {/* Public: director console sign-in AND the hosted "Login with SIS" page for Marsad */}
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <RequireDirector>
            <Layout />
          </RequireDirector>
        }
      >
        <Route path="/" element={<Navigate to="/universities" replace />} />
        <Route path="/universities" element={<Universities />} />
        <Route path="/students" element={<Students />} />
        <Route path="/instructors" element={<Instructors />} />
        <Route path="/courses" element={<Courses />} />
        <Route path="/sections" element={<Sections />} />
      </Route>
      <Route path="*" element={<main><h1>Page not found</h1></main>} />
    </Routes>
  );
}
