export const TODAY_KEY = ['dashboard', 'today'];

export const NOTIFICATIONS_KEY = ['notifications'];

// Exams: the Proctoring page and the header's flag counter read the same cache entries.
export const EXAMS_KEY = ['exams'];
export const EXAMS_AWAITING_REVIEW_KEY = ['exams', 'awaiting-review'];
export const examKey = (examId) => ['exam', examId];
