// The first few things to read, per role: each step opens a topic.
export const GETTING_STARTED = {
  instructor: [
    { topic: 'signing-in', label: 'Sign in' },
    { topic: 'dashboard', label: 'Read your dashboard' },
    { topic: 'take-attendance', label: 'Take attendance' },
    { topic: 'run-exam', label: 'Run an exam' },
    { topic: 'reports', label: 'Check your reports' },
  ],
  director: [
    { topic: 'signing-in', label: 'Sign in' },
    { topic: 'face-enrollment', label: 'Enroll faces' },
    { topic: 'absence-thresholds', label: 'Set absence thresholds' },
    { topic: 'take-attendance', label: 'Take attendance' },
    { topic: 'reports', label: 'Read the reports' },
  ],
  student: [
    { topic: 'signing-in', label: 'Sign in' },
    { topic: 'your-attendance', label: 'How attendance is taken' },
    { topic: 'your-record', label: 'See your record' },
    { topic: 'privacy', label: 'What is kept about you' },
  ],
};
