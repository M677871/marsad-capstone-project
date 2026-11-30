// Practice mode: made-up people and a made-up course, held only in the page's memory. Nothing
// here is sent anywhere, and the names match no seeded student.
export const PRACTICE = [
  {
    id: 'practice-attendance',
    title: 'Practice: take attendance',
    summary: 'Run a pretend class: start the camera, review its marks, end and finalize.',
    topic: 'take-attendance',
  },
  {
    id: 'practice-flag',
    title: 'Practice: review a flag',
    summary: 'Review a pretend exam flag: open it, watch its clip, then confirm or dismiss it.',
    topic: 'review-flags',
  },
];

export const PRACTICE_COURSE = { code: 'PRAC 101', name: 'Practice class', room: 'Room 0' };

// What the pretend camera "sees" when you start it.
export const PRACTICE_ROSTER = [
  { id: 'p1', name: 'Nadia Saab', seen: 'marked', confidence: 0.93 },
  { id: 'p2', name: 'Ziad Matar', seen: 'marked', confidence: 0.88 },
  { id: 'p3', name: 'Hiba Saleh', seen: 'marked', confidence: 0.91 },
  { id: 'p4', name: 'Rami Daher', seen: 'suggested', confidence: 0.42 },
  { id: 'p5', name: 'Tala Nader', seen: 'none' },
  { id: 'p6', name: 'Fadi Khoury', seen: 'none' },
];

export const PRACTICE_FLAG = {
  student: 'Ziad Matar',
  what: 'Phone',
  time: '10:42',
  confidence: 0.87,
};
