// Who a piece of Help is for. A topic for other roles stays reachable under "Other roles"; only
// a restricted one (the contact details, which the Contact page also keeps to directors) is not.
export const ALL = ['student', 'instructor', 'director'];
export const TEACHING = ['instructor', 'director'];
export const DIRECTORS = ['director'];
export const STUDENTS = ['student'];

export const ROLE_NAME = { student: 'students', instructor: 'instructors', director: 'directors' };

export const CATEGORIES = [
  {
    id: 'attendance',
    title: 'Attendance',
    icon: 'attendance',
    description: 'Taking the register, finalizing it, and what absences set off.',
  },
  {
    id: 'exams',
    title: 'Exams & Proctoring',
    icon: 'exams',
    description: 'Running an exam, arrivals, flags for review and their clips.',
  },
  {
    id: 'reports',
    title: 'Reports',
    icon: 'reports',
    description: 'Overviews, the attendance matrix, one student’s record, exports.',
  },
  {
    id: 'director',
    title: 'Director tools',
    icon: 'director',
    description: 'Face enrollment and each course’s absence thresholds.',
  },
  {
    id: 'account',
    title: 'Account',
    icon: 'account',
    description: 'Signing in, your dashboard, notifications and privacy.',
  },
  {
    id: 'troubleshooting',
    title: 'Troubleshooting',
    icon: 'troubleshooting',
    description: 'Step-by-step fixes, and answers to common questions.',
  },
];

export const CATEGORY = Object.fromEntries(CATEGORIES.map((category) => [category.id, category]));

// Visible to this role as one of its own topics.
export const isFor = (item, role) => !item.roles || item.roles.includes(role);
// Reachable at all: everything except restricted items for other roles.
export const isReachable = (item, role) => isFor(item, role) || !item.restricted;
