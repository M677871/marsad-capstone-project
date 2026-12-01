import { STUDENTS, TEACHING } from './categories.js';

// "What's wrong?" guides: a question at a time, each path ending in a solution. Every solution
// keeps the original troubleshooting answer; the questions only route to the right one.
export const GUIDES = [
  {
    id: 'trouble-no-session',
    roles: TEACHING,
    title: '“There is no session scheduled right now.”',
    start: 'kind',
    nodes: {
      kind: {
        question: 'Which class are you trying to take attendance for?',
        options: [
          { label: 'A class on my regular timetable', next: 'ended' },
          { label: 'A make-up or extra class', next: 'extra' },
        ],
      },
      ended: {
        question: 'Has the class already ended?',
        options: [
          { label: 'No, it is on right now', next: 'timetable' },
          { label: 'Yes, it has ended', next: 'finished' },
        ],
      },
      timetable: {
        solution: (
          <p>
            Marsad found nothing on your timetable at this moment in the university&apos;s time
            zone. Check the section&apos;s schedule in the SIS, or add an extra session. Marsad picks
            up a change made in the SIS on its next sync.
          </p>
        ),
        topic: 'take-attendance',
      },
      finished: {
        solution: (
          <p>
            A session disappears as soon as it ends. If you started it, it waits under{' '}
            <strong>Waiting to be finalized</strong> on the Attendance page:{' '}
            <strong>Review and finalize</strong> opens it.
          </p>
        ),
        topic: 'take-attendance',
      },
      extra: {
        solution: (
          <p>
            Add it first: under <strong>Extra sessions</strong> on the Attendance page, choose one of
            your own sections, a date and a start and end time, and click{' '}
            <strong>Add extra session</strong>. It cannot be in the past. When its time comes, it is
            detected like any other session.
          </p>
        ),
        topic: 'extra-sessions',
      },
    },
  },
  {
    id: 'trouble-camera',
    roles: TEACHING,
    title: 'The camera does not start',
    start: 'asked',
    nodes: {
      asked: {
        question: 'Did your browser ask for permission to use the camera?',
        options: [
          { label: 'Yes, and I blocked it', next: 'blocked' },
          { label: 'Yes, I allowed it, but there is no picture', next: 'busy' },
          { label: 'No, it never asked', next: 'secure' },
        ],
      },
      blocked: {
        solution: (
          <p>
            Allow camera access in the browser&apos;s site settings, then click{' '}
            <strong>Start camera</strong> again.
          </p>
        ),
      },
      busy: {
        question: 'Is another app using the camera, such as a video call?',
        options: [
          { label: 'Yes', next: 'closeOther' },
          { label: 'No, or I am not sure', next: 'secure' },
        ],
      },
      closeOther: {
        solution: (
          <p>
            Close any other app that is using the camera, then click <strong>Start camera</strong>{' '}
            again.
          </p>
        ),
      },
      secure: {
        question: 'Does the address in the browser start with https://?',
        options: [
          { label: 'No', next: 'https' },
          { label: 'Yes', next: 'stillFailing' },
        ],
      },
      https: {
        solution: (
          <p>
            Browsers only allow cameras on secure (https) pages, so ask your administrator if the
            address does not start with https.
          </p>
        ),
      },
      stillFailing: {
        solution: (
          <p>
            Allow camera access when the browser asks, or in its site settings. Close any other app
            that is using the camera. If it still does not start, tell your administrator. You can
            take the register by hand meanwhile with <strong>Mark present</strong>.
          </p>
        ),
      },
    },
  },
  {
    id: 'trouble-recognition',
    roles: TEACHING,
    title: 'A student is never recognised',
    start: 'enrolled',
    nodes: {
      enrolled: {
        question: 'Is the student enrolled? A director can see this under Face enrollment.',
        options: [
          { label: 'No, or I do not know', next: 'notEnrolled' },
          { label: 'Yes, but listed with an older model', next: 'olderModel' },
          { label: 'Yes, enrolled', next: 'conditions' },
        ],
      },
      notEnrolled: {
        solution: (
          <p>
            They may not be enrolled: a director can check under <strong>Face enrollment</strong> and
            enroll them. You can always mark them present yourself.
          </p>
        ),
        topic: 'face-enrollment',
      },
      olderModel: {
        solution: (
          <p>
            A student enrolled with an older model was enrolled before the recognition model
            changed and has to be enrolled again, by a director under{' '}
            <strong>Face enrollment</strong>. You can always mark them present yourself.
          </p>
        ),
        topic: 'face-enrollment',
      },
      conditions: {
        solution: (
          <p>
            Good light on faces and a camera that is not too far away both help. You can always mark
            them present yourself.
          </p>
        ),
      },
    },
  },
  {
    id: 'trouble-model',
    roles: TEACHING,
    title: 'An error says the face recognition model is not loaded',
    start: 'fix',
    nodes: {
      fix: {
        solution: (
          <p>
            The recognition model is not running on the server. Everything else keeps working, and
            you can take attendance by hand. Tell your administrator.
          </p>
        ),
      },
    },
  },
  {
    id: 'trouble-failed-message',
    roles: TEACHING,
    title: 'A message shows as failed',
    start: 'setUp',
    nodes: {
      setUp: {
        question: 'Does the Notifications page say that email or WhatsApp is not set up?',
        options: [
          { label: 'Yes', next: 'server' },
          { label: 'No', next: 'reason' },
        ],
      },
      reason: {
        question: 'Does its reason mention connecting, for example “Error connecting” or “getaddrinfo failed”?',
        options: [
          { label: 'Yes', next: 'connection' },
          { label: 'No', next: 'details' },
        ],
      },
      connection: {
        solution: (
          <p>
            The server could not reach the mail service at that moment, usually because its
            internet connection dropped. Once the connection is back, press{' '}
            <strong>Retry</strong> beside the message on the Notifications page.
          </p>
        ),
        topic: 'notifications',
      },
      server: {
        solution: (
          <p>
            Email or WhatsApp is not set up on the server, so those messages are recorded as failed
            instead of being sent. Tell your administrator. Once it is set up,{' '}
            <strong>Retry</strong> beside each failed message sends it.
          </p>
        ),
        topic: 'notifications',
      },
      details: {
        solution: (
          <p>
            The SIS has no valid address or international-format phone number (+961…) for that
            person. The reason is on the Notifications page; the details are corrected in the SIS.
            Then press <strong>Retry</strong> beside the message.
          </p>
        ),
        topic: 'notifications',
      },
    },
  },
  {
    id: 'trouble-drop-failed',
    roles: TEACHING,
    title: 'A Yes to a drop decision failed',
    start: 'fix',
    nodes: {
      fix: {
        solution: (
          <p>
            The SIS refused or was unreachable. Nothing was changed in Marsad, and the decision stays
            open. Try again later.
          </p>
        ),
        topic: 'absence-automation',
      },
    },
  },
  {
    id: 'trouble-pairing',
    roles: TEACHING,
    title: '“Too many pairing attempts from this device.”',
    start: 'expired',
    nodes: {
      expired: {
        question: 'Has the exam ended, or was the code made more than three hours ago?',
        options: [
          { label: 'Yes', next: 'newCode' },
          { label: 'No', next: 'wait' },
        ],
      },
      newCode: {
        solution: (
          <p>
            That code no longer works: a code works only for its exam, until the exam ends or the
            code expires. If the exam is still running, make a new one under{' '}
            <strong>Extra room cameras</strong> with <strong>Get a pairing code</strong>.
          </p>
        ),
        topic: 'room-cameras',
      },
      wait: {
        solution: <p>Wait up to ten minutes on that device, then enter the code again, carefully.</p>,
        topic: 'room-cameras',
      },
    },
  },
  {
    id: 'trouble-extra-session',
    roles: TEACHING,
    title: 'An extra session cannot be removed',
    start: 'fix',
    nodes: {
      fix: {
        solution: (
          <p>
            Attendance has already been taken in that extra session, so it cannot be removed. Its
            attendance records are kept.
          </p>
        ),
        topic: 'extra-sessions',
      },
    },
  },
  {
    id: 'trouble-missing-session',
    roles: STUDENTS,
    title: 'My record is missing a session',
    start: 'fix',
    nodes: { fix: { solution: <p>It appears once your instructor finalizes it.</p>, topic: 'your-record' } },
  },
  {
    id: 'trouble-marked-absent',
    roles: STUDENTS,
    title: 'I was marked absent but I was there',
    start: 'fix',
    nodes: { fix: { solution: <p>Speak to your instructor.</p> } },
  },
  {
    id: 'trouble-no-messages',
    roles: STUDENTS,
    title: 'I am not getting any messages',
    start: 'fix',
    nodes: {
      fix: {
        solution: (
          <p>
            Messages go to the email address and phone number the SIS holds for you. Ask your
            university to correct them there.
          </p>
        ),
      },
    },
  },
];

export const GUIDE = Object.fromEntries(GUIDES.map((guide) => [guide.id, guide]));
