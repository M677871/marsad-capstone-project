import { ALL, DIRECTORS, STUDENTS, TEACHING } from './categories.js';

// Frequently asked questions. Every answer restates something the topics already say, with a
// link to the topic that explains it in full.
export const FAQ = [
  {
    id: 'faq-password',
    roles: ALL,
    question: 'Does Marsad store my password?',
    answer: (
      <p>
        No. It passes your username and password to your university&apos;s SIS once, when you sign
        in, and never stores them.
      </p>
    ),
    topic: 'signing-in',
  },
  {
    id: 'faq-signed-out',
    roles: ALL,
    question: 'Why do I have to sign in again?',
    answer: (
      <p>
        You stay signed in for this browser tab only, so closing the tab signs you out. The
        SIS&apos;s pass also expires after a working day.
      </p>
    ),
    topic: 'signing-in',
  },
  {
    id: 'faq-when-absent',
    roles: TEACHING,
    question: 'When does an absence count?',
    answer: (
      <p>
        Only once it is final: when you click <strong>Finalize attendance</strong> for a class, or
        when an exam&apos;s register settles. An absence from a session that is not finalized yet
        does not count.
      </p>
    ),
    topic: 'take-attendance',
  },
  {
    id: 'faq-one-frame',
    roles: TEACHING,
    question: 'Can one camera frame mark a student present?',
    answer: (
      <p>
        No. A student is marked present only after the camera has recognised them several times in
        a few seconds, and the mark still shows as <strong>AI · unreviewed</strong> until you review
        it.
      </p>
    ),
    topic: 'take-attendance',
  },
  {
    id: 'faq-change-after-finalize',
    roles: TEACHING,
    question: 'Can I change a register after finalizing it?',
    answer: (
      <p>
        No. After you finalize, the session&apos;s records can no longer be changed, and the class
        shows <strong>Attendance finalized</strong>. Review the lists before you finalize.
      </p>
    ),
    topic: 'take-attendance',
  },
  {
    id: 'faq-flag-meaning',
    roles: TEACHING,
    question: 'Does a flag mean a student did something wrong?',
    answer: (
      <p>
        No. A flag is something to look at, not a conclusion. Only you decide:{' '}
        <strong>Confirm</strong> or <strong>Dismiss</strong>, after watching its clip.
      </p>
    ),
    topic: 'review-flags',
  },
  {
    id: 'faq-clip-access',
    roles: ALL,
    question: 'Who can watch an exam clip, and for how long is it kept?',
    answer: (
      <p>
        Only the flagged student&apos;s own instructor and the directors, inside Marsad. Clips are
        never emailed, sent by WhatsApp or shown to students, and they are deleted automatically:
        sooner for a dismissed flag than for a confirmed or unreviewed one.
      </p>
    ),
    topic: 'privacy',
  },
  {
    id: 'faq-drop-email',
    roles: TEACHING,
    question: 'Are drop decisions emailed?',
    answer: (
      <p>
        No. They are asked inside Marsad only, on the dashboard and as a live alert. The student is
        not told at that point.
      </p>
    ),
    topic: 'absence-automation',
  },
  {
    id: 'faq-sis-down',
    roles: TEACHING,
    question: 'What if the SIS is down when I answer Yes to a drop?',
    answer: (
      <p>
        Nothing changes in Marsad. The student is dropped in the SIS first and only then in Marsad,
        so if the SIS refuses or cannot be reached, the error is shown and the question stays open
        for you to try again.
      </p>
    ),
    topic: 'absence-automation',
  },
  {
    id: 'faq-paired-camera',
    roles: TEACHING,
    question: 'Can a paired room camera see names or flags?',
    answer: (
      <p>
        No. A paired device can send pictures and nothing else: it never sees the roster, names or
        flags.
      </p>
    ),
    topic: 'room-cameras',
  },
  {
    id: 'faq-bar-colours',
    roles: TEACHING,
    question: 'What do the bar colours in Absences this semester mean?',
    answer: (
      <p>
        Where each student stands: green below the warning threshold, amber at it, red at or above
        the drop threshold — the same as <strong>Absence standing</strong>. The table view says the
        standing in words.
      </p>
    ),
    topic: 'reports',
  },
  {
    id: 'faq-threshold-change',
    roles: DIRECTORS,
    question: 'When does a change to a course’s thresholds apply?',
    answer: <p>From the next absence onwards.</p>,
    topic: 'absence-thresholds',
  },
  {
    id: 'faq-enrollment-photos',
    roles: DIRECTORS,
    question: 'Are enrollment photos kept?',
    answer: (
      <p>
        No. Each photo becomes a set of numbers the model can compare, and the image is discarded.
      </p>
    ),
    topic: 'face-enrollment',
  },
  {
    id: 'faq-student-sees',
    roles: STUDENTS,
    question: 'Can I see other students’ attendance?',
    answer: (
      <p>
        No. <strong>Reports</strong> shows your own record, and only yours.
      </p>
    ),
    topic: 'your-record',
  },
  {
    id: 'faq-student-late',
    roles: STUDENTS,
    question: 'I arrived late to an exam. Am I absent?',
    answer: <p>Not if you arrived within the grace window: that still counts as present.</p>,
    topic: 'your-attendance',
  },
];
