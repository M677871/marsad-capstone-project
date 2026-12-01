import { ALL, DIRECTORS, STUDENTS, TEACHING } from './categories.js';
import { CONTACT } from './contact.jsx';
import { PRIVACY } from './privacy.jsx';

// Every Help topic. `body` is the full text, shown under "Full details"; `summary` is the one
// line shown first. Every label in bold is the one the app shows. `legacy` keeps links to the
// old single-page Help (#help-…) working.
export const TOPICS = [
  {
    id: 'signing-in',
    legacy: ['help-signing-in'],
    category: 'account',
    title: 'Signing in',
    roles: ALL,
    summary:
      'Sign in with your SIS username or email and password. Marsad never stores your password, and you stay signed in for this browser tab only.',
    keywords: 'login log in password session sign out tab expires',
    body: (
      <>
        <p>
          Type your username or email and your SIS password on the sign-in page and choose{' '}
          <strong>Login</strong>. Marsad passes them to your university&apos;s SIS in the
          background and never stores your password; the SIS answers with a signed pass that says
          who you are, and Marsad checks that signature.
        </p>
        <p>
          Your role, your courses and your contact details all come from the SIS. If something is
          wrong or missing, it has to be corrected in the SIS — Marsad picks up the change on its
          next sync.
        </p>
        <p>
          You stay signed in for this browser tab only. Closing the tab signs you out, and so
          does <strong>Sign out</strong> at the top right (on a phone, in the menu behind the
          three-line button). The SIS&apos;s pass also expires after a working day, and then you
          simply sign in again.
        </p>
      </>
    ),
  },
  {
    id: 'dashboard',
    legacy: ['help-dashboard'],
    category: 'account',
    title: 'Your dashboard',
    roles: TEACHING,
    summary:
      'Today’s sessions that have not finished yet, and the drop decisions waiting for you.',
    keywords: 'home today classes no classes scheduled needs your decision',
    body: (
      <>
        <p>
          The dashboard lists today&apos;s sessions that have not finished yet. A session
          disappears from it as soon as it ends. On a day with nothing left to teach it says{' '}
          <strong>No classes scheduled today</strong> — that is not an error — with shortcuts to
          Attendance and Reports.
        </p>
        <p>
          Drop decisions waiting for you also appear here, grouped by course, under{' '}
          <strong>Needs your decision</strong>. They stay until you answer them.
        </p>
      </>
    ),
  },
  {
    id: 'take-attendance',
    legacy: ['help-attendance'],
    category: 'attendance',
    title: 'Take attendance',
    roles: TEACHING,
    summary:
      'Open Attendance, start the camera, review what it marked, then finalize. Absences count only once you click Finalize attendance.',
    keywords: 'register camera start roll call present absent finalize review confirm',
    tutorial: 'attendance',
    diagram: 'finalize',
    practice: 'practice-attendance',
    body: (
      <>
        <p>
          Open <strong>Attendance</strong>. Marsad reads the time in your university&apos;s time
          zone and finds the session you are teaching right now, from your SIS timetable or from
          an extra session you added. There is no course to pick. If nothing matches the current
          time, the page says so and there is nothing to take attendance for. When several of your
          sections of the same course meet at the same time, they are one combined session, and
          each student is still recorded under their own section.
        </p>
        <ol>
          <li>
            Click <strong>Take attendance</strong>, then <strong>Start camera</strong>. Your
            browser asks for permission to use the camera the first time. Point it at the room.
          </li>
          <li>
            A student is marked present only after the camera has recognised them several times
            in a few seconds, so one lucky frame is never enough. Those marks show as{' '}
            <strong>AI · unreviewed</strong>. Click <strong>Confirm</strong> to accept one, or{' '}
            <strong>Not present</strong> if it is wrong.
          </li>
          <li>
            <strong>Needs your decision</strong> lists faces that looked close to a student but not
            close enough to mark on their own. Nothing is recorded until you click{' '}
            <strong>Mark present</strong> or <strong>Dismiss</strong>.
          </li>
          <li>
            <strong>Not seen yet</strong> is the rest of the roster. These students are not absent
            — not yet. Use <strong>Mark present</strong> for anyone the camera missed.
          </li>
          <li>
            <strong>End session</strong> stops the camera. A session also ends by itself at its
            scheduled end time. Ending decides nothing: the session moves to{' '}
            <strong>Waiting to be finalized</strong> on the Attendance page.
          </li>
          <li>
            <strong>Finalize attendance</strong> is the step that counts. Everyone not marked
            present becomes absent, and only then do those absences count towards warning letters
            and drop decisions. After you finalize, the session&apos;s records can no longer be
            changed, so review the lists first.
          </li>
        </ol>
        <p>
          A class is finalized once: afterwards its card shows <strong>Attendance finalized</strong>{' '}
          instead of <strong>Take attendance</strong>, and its register is in Reports.
        </p>
        <p>
          Every change you make by hand is logged with who made it and what it replaced. Marsad
          always records whether the model or a person set each mark.
        </p>
      </>
    ),
  },
  {
    id: 'extra-sessions',
    legacy: ['help-extra-sessions'],
    category: 'attendance',
    title: 'Extra sessions',
    roles: TEACHING,
    summary:
      'Teaching outside your timetable? Add an extra session for one of your sections; it is detected like any other when its time comes.',
    keywords: 'make-up class adhoc ad-hoc add extra session remove schedule',
    body: (
      <>
        <p>
          Teaching outside your regular timetable, such as a make-up class? Under{' '}
          <strong>Extra sessions</strong> on the Attendance page, choose one of your own sections,
          a date and a start and end time, and click <strong>Add extra session</strong>. It cannot
          be in the past. When its time comes, it is detected like any other session. Extra
          sessions exist only in Marsad and are never written back to the SIS.{' '}
          <strong>Remove</strong> deletes one you no longer need.
        </p>
        <p>
          Once attendance has been taken in an extra session it cannot be removed, and its
          attendance records are kept.
        </p>
      </>
    ),
  },
  {
    id: 'absence-automation',
    legacy: ['help-automation'],
    category: 'attendance',
    title: 'Absence warnings and drop decisions',
    roles: TEACHING,
    summary:
      'At the warning threshold the student and their instructor are warned once; at the drop threshold you are asked, inside Marsad, whether to drop the student.',
    keywords: 'threshold warning letter drop decision yes no reminder sis re-ask',
    diagram: 'automation',
    body: (
      <>
        <p>
          Each course has three numbers, set by the director under{' '}
          <strong>Absence automation</strong>: when to warn, when to ask about dropping the
          student, and how often to ask again. A student&apos;s absence count is the number of
          their final absences in that course this semester — from finalized sessions and from
          settled exams. An absence from a session that is not finalized yet does not count.
        </p>
        <ul>
          <li>
            <strong>Warning letter.</strong> When the count reaches the warning threshold, the
            student and the instructor of their section each get an email and a WhatsApp message.
            This happens once per student per course.
          </li>
          <li>
            <strong>Drop decision.</strong> When the count reaches the drop threshold, the
            student&apos;s instructor is asked inside Marsad, on the dashboard and as a live alert
            if Marsad is open. Directors see these decisions too and can answer them. This is never
            emailed, and the student is not told at this point.
          </li>
          <li>
            <strong>Yes, drop ‹student›</strong> (confirmed with <strong>Yes, Drop Student</strong>)
            drops the student in the SIS first and only then in Marsad. If the SIS refuses or
            cannot be reached, nothing changes in Marsad, the error is shown, and the question stays
            open so you can try again.
          </li>
          <li>
            <strong>No, keep ‹student›</strong> keeps the student. They get a reminder by email and
            WhatsApp, and you are asked again after the set number of further absences.
          </li>
        </ul>
        <p>
          For example, with warning 3, drop 6 and ask again every 1: the third absence sends the
          warning letters, the sixth asks you, a No sends the reminder and asks you again at the
          seventh, and a Yes removes the student from the course.
        </p>
        <p>
          Every decision is logged with who made it and when. Each student is decided on their own,
          even when a whole class reaches the threshold together.
        </p>
      </>
    ),
  },
  {
    id: 'your-attendance',
    legacy: ['help-student-attendance'],
    category: 'attendance',
    title: 'How your attendance is taken',
    roles: STUDENTS,
    summary:
      'You do not need to do anything: a camera recognises you, and your instructor reviews the result before it becomes your record.',
    keywords: 'student messages warning reminder exam absence recorded clip',
    body: (
      <>
        <p>
          You do not need to do anything. In class, your instructor&apos;s camera recognises you,
          and your instructor reviews the result before it becomes your record. In an exam, the
          room camera recognises you as you arrive. Arriving within the grace window still counts
          as present.
        </p>
        <p>You may receive these messages, by email and by WhatsApp:</p>
        <ul>
          <li>
            <strong>Attendance warning</strong>, when your absences in a course reach the level
            your university has set.
          </li>
          <li>
            <strong>Attendance reminder</strong>, if your instructor decided to keep you in a course
            after further absences.
          </li>
          <li>
            <strong>Exam absence</strong>, if you were not recognised by the time an exam&apos;s
            grace window closed.
          </li>
        </ul>
        <p>
          Exams are recorded for integrity review. If the system or an invigilator flags something
          during an exam, a short video of that moment is kept for your instructor to review, and
          deleted automatically after a period your university sets. Nothing else from the cameras
          is kept.
        </p>
      </>
    ),
  },
  {
    id: 'run-exam',
    legacy: ['help-exams'],
    category: 'exams',
    title: 'Run an exam',
    roles: TEACHING,
    summary:
      'Start the exam over every section in the hall, let the camera recognise arrivals during the grace window, and the register settles by itself.',
    keywords: 'proctoring start exam grace window arrivals register settle absent duration',
    tutorial: 'exam',
    diagram: 'exam',
    body: (
      <>
        <p>
          On <strong>Proctoring</strong>, under <strong>Start an exam</strong>, tick every section
          sitting in the hall — they can belong to different courses. Then set the duration and the
          grace window (120 and 15 minutes unless you change them) and click{' '}
          <strong>Start exam</strong>. A student enrolled in two of the chosen sections is named
          and the exam is not started, because nobody can sit two papers at once.
        </p>
        <p>
          While the exam shows <strong>Students arriving</strong> (the grace window), click{' '}
          <strong>Start camera</strong>. Recognised students show as <em>seen</em> with the time.
          Nobody is absent yet. The register settles when the grace window closes: at its time,
          when you click <strong>Settle the register now</strong>, or when you end the exam. At
          that moment, anyone not recognised is marked absent. They and the instructor of their own
          section each get an email and a WhatsApp message, and the absence counts towards the
          course&apos;s warning and drop thresholds.
        </p>
        <p>
          Once the register has settled the exam shows <strong>Monitoring</strong>: the camera
          watches each recognised student&apos;s seat for three conditions. A condition has to last
          before it is flagged, so a glance away does nothing. By default:
        </p>
        <ul>
          <li>
            <strong>Face not visible</strong>: someone is in the seat but no face has been seen
            for 25 seconds. Students look down to write, so this one is deliberately slow.
          </li>
          <li>
            <strong>More than one person</strong>: two or more people in one seat for 6 seconds.
          </li>
          <li>
            <strong>Phone</strong>: a phone in the seat for 3 seconds.
          </li>
        </ul>
        <p>
          <strong>End exam</strong> stops everything, and an exam also ends by itself at its
          scheduled end. An ended exam that still has flags nobody has reviewed stays on the
          Proctoring page under <strong>Ended — flags still to review</strong> until every flag is
          confirmed or dismissed.
        </p>
      </>
    ),
  },
  {
    id: 'review-flags',
    category: 'exams',
    title: 'Review a flag and its clip',
    roles: TEACHING,
    summary:
      'A flag is something to look at, not a conclusion. Watch its short clip, then Confirm or Dismiss; only you decide.',
    keywords: 'proctoring flagged for review confirm dismiss clip watch acknowledge flag incident',
    tutorial: 'flags',
    practice: 'practice-flag',
    body: (
      <>
        <p>
          Each flag appears under <strong>Flagged for review</strong> with the time, the student,
          what was seen and how confident the model was. A flag is something to look at, not a
          conclusion. Only you decide: <strong>Confirm</strong> or <strong>Dismiss</strong>. A
          detection that could not be tied to a seat is kept and shown as <em>not identified</em>{' '}
          rather than guessed at.
        </p>
        <p>
          A new flag also appears at the top of the exam as a red card with the student, what was
          seen, the time and the confidence. It stays until you act: <strong>Review</strong> takes
          you to its row, and <strong>Acknowledge</strong> hides the card in this tab while the
          flag itself stays unreviewed. Until you review it, the student&apos;s rows are tinted
          red. The red number beside <strong>Proctoring</strong> in the menu counts every flag
          still waiting for review, across your exams.
        </p>
        <p>
          <strong>Each flag has a short clip</strong>: from a few seconds before the condition
          began to a few seconds after it ended, cropped to the student&apos;s seat. It shows{' '}
          <em>Clip processing</em> until the moment is over, then <strong>Watch clip</strong> opens
          it with the flagged moment marked, and Confirm and Dismiss beside it. Only the
          student&apos;s own instructor and the directors can watch it. Clips stay inside Marsad —
          they are never emailed or sent by WhatsApp — and are deleted automatically: sooner for a
          dismissed flag than for a confirmed or unreviewed one. The exam start screen shows the
          exact periods.
        </p>
        <p>
          <strong>Flag incident</strong> is for anything the cameras cannot judge: press it beside
          a seated student, or for a whole camera, and it becomes a flag like the others, with a
          clip of the seconds before and after the press.
        </p>
      </>
    ),
  },
  {
    id: 'room-cameras',
    legacy: ['help-room-cameras'],
    category: 'exams',
    title: 'Extra room cameras',
    roles: TEACHING,
    summary:
      'Pair a tablet or a second laptop as another camera with a one-time code; it can send pictures and nothing else.',
    keywords: 'pairing code tablet laptop camera station start streaming hall',
    body: (
      <>
        <p>
          A large hall can use more cameras, such as a tablet or a second laptop. On the running
          exam, under <strong>Extra room cameras</strong>, say where the device is (for example
          &ldquo;Back of hall&rdquo;) and click <strong>Get a pairing code</strong>. On the other
          device, open <strong>/camera</strong> on this site, enter the code and click{' '}
          <strong>Start streaming</strong>.
        </p>
        <p>
          The code is shown only once. It works only for that exam, and only until the exam ends or
          the code expires (three hours by default). The paired device can send pictures and
          nothing else: it never sees the roster, names or flags. Anyone who has the code can
          stream into the exam, so read it off the screen rather than messaging it. After too many
          wrong codes, a device has to wait up to ten minutes before trying again.
        </p>
      </>
    ),
  },
  {
    id: 'reports',
    legacy: ['help-reports'],
    category: 'reports',
    title: 'Reports',
    roles: TEACHING,
    summary:
      'Choose a semester and a course, then read the overview, the attendance matrix, each student, past exams and sessions. Reports are never emailed.',
    keywords:
      'overview attendance matrix students exams sessions export csv excel absences this semester single day filter section',
    tutorial: 'reports',
    body: (
      <>
        <p>
          Reports are there when you open them and are never emailed. Choose a{' '}
          <strong>Semester</strong> and a <strong>Course</strong> (and, if you like, a{' '}
          <strong>Section</strong> and a <strong>From</strong> and <strong>To</strong> date), then
          pick a tab:
        </p>
        <ul>
          <li>
            <strong>Overview</strong>: the course at a glance.
            <ul>
              <li>
                <strong>Absences this semester</strong> lists every student with at least one
                absence. The count is the same one the warning letters use. The attendance rate is
                over the finalized sessions and exams the student was on the roster for, so someone
                who joined in week five is not shown as missing weeks one to four. The total is
                shown beside each percentage. Each bar is coloured by where the student stands, as
                in <strong>Absence standing</strong>: green below the warning threshold, amber at
                it, red at or above the drop threshold. The key names the colours, and the table
                view says the standing in words.
              </li>
              <li>
                <strong>A single day</strong> shows who was absent that day, from finalized
                sessions only. It opens on today; the arrows step a day back or forward and{' '}
                <strong>Today</strong> comes back. If a session that day has not been finalized,
                the report says so, because its absences do not exist yet.
              </li>
            </ul>
          </li>
          <li>
            <strong>Attendance Matrix</strong>: a row per student and a column per session, with a
            legend for the marks.
          </li>
          <li>
            <strong>Students</strong>: each student&apos;s totals and standing. Click a name to
            open their record: attendance timeline, drop decisions, notices, exams and manual
            changes.
          </li>
          <li>
            <strong>Exams</strong> and <strong>Sessions</strong> open the full record of each one
            (<strong>Open report</strong>, <strong>View register</strong>). An exam report lists
            who was present, who was absent and every flag with its review. An exam that is still
            running is marked as not settled yet.
          </li>
        </ul>
        <p>
          Tables can be downloaded with <strong>Export CSV</strong> or <strong>Export Excel</strong>.
        </p>
      </>
    ),
  },
  {
    id: 'your-record',
    category: 'reports',
    title: 'Your record',
    roles: STUDENTS,
    summary: 'Reports shows your own record, and only yours.',
    keywords: 'student my attendance my courses my sessions my exams rate',
    body: (
      <p>
        <strong>Reports</strong> shows your own record, and only yours: each course&apos;s
        attendance rate and every finalized session and exam. A session your instructor has not
        finalized yet does not appear. If something looks wrong, speak to your instructor.
      </p>
    ),
  },
  {
    id: 'face-enrollment',
    legacy: ['help-director'],
    category: 'director',
    title: 'Face enrollment',
    roles: DIRECTORS,
    summary:
      'Enroll a student from 3 to 5 photos, then check it works. The photos themselves are never stored.',
    keywords: 'enroll photos camera take photo check it works capture older model duplicate twins delete',
    tutorial: 'enrollment',
    body: (
      <>
        <p>
          As a director you see every course and section in your university, and two extra pages
          in the menu under your name (on a phone, in the menu behind the three-line button):{' '}
          <strong>Face enrollment</strong> and <strong>Absence automation</strong>.
        </p>
        <p>
          <strong>Face enrollment.</strong> Choose a student and give 3 to 5 photos, taken with the
          camera (<strong>Start camera</strong>, then <strong>Take photo</strong>) or chosen from
          files, then click <strong>Enroll ‹student›</strong>. Each photo must show exactly one
          face, and the photos must agree with each other. Then use{' '}
          <strong>Check it works</strong> (<strong>Capture and check</strong>) to capture the
          student once more and see whether they are recognised. The photos themselves are never
          stored: each one becomes a set of numbers the model can compare, and the image is
          discarded. A student listed with an <em>older model</em> was enrolled before the
          recognition model changed and has to be enrolled again.{' '}
          <strong>Delete enrollment</strong> removes a student&apos;s enrollment.
        </p>
        <p>
          If the photos look like a student who is already enrolled, Marsad stops and asks you. It
          names the student, and the choice is yours: <strong>Use a different photo</strong>, or,
          for a faint resemblance, <strong>This is a different person — enroll</strong>. For people
          who are genuinely alike, such as identical twins,{' '}
          <strong>These are different people (e.g. twins)</strong> asks for a written reason, which
          is recorded with your name. A photo file that is already enrolled for another student
          cannot be used.
        </p>
      </>
    ),
  },
  {
    id: 'absence-thresholds',
    category: 'director',
    title: 'Absence thresholds',
    roles: DIRECTORS,
    summary:
      'Each course’s warning, drop and ask-again numbers. A change applies from the next absence onwards.',
    keywords: 'absence automation warning after ask to drop after ask again every course settings',
    body: (
      <p>
        <strong>Absence automation.</strong> The warning, drop and ask-again numbers for each
        course (<strong>Warning after</strong>, <strong>Ask to drop after</strong>,{' '}
        <strong>Ask again every</strong>, then <strong>Save</strong>). A change applies from the
        next absence onwards.
      </p>
    ),
  },
  {
    id: 'notifications',
    legacy: ['help-notifications'],
    category: 'account',
    title: 'Notifications',
    roles: TEACHING,
    summary:
      'Every warning letter, reminder and exam-absence notice Marsad tried to send, with its channel and result.',
    keywords: 'email whatsapp failed sent message log phone number retry resend',
    body: (
      <>
        <p>
          <strong>Notifications</strong> in the menu under your name (on a phone, in the menu behind
          the three-line button) lists every warning letter, reminder (<strong>Drop reminder</strong>)
          and exam-absence notice Marsad tried to send, with its channel and result. If email or
          WhatsApp is not set up on the server, the page says so, and those messages are recorded as{' '}
          <em>failed</em> rather than quietly skipped. A message also fails when the SIS has no
          address or phone number for the person. The number has to be in international format
          (+961…), and it is corrected in the SIS.
        </p>
        <p>
          A failed message is never sent again by itself. Once the cause is fixed (the server set up,
          the address corrected in the SIS, or the connection back), <strong>Retry</strong> beside it
          sends the very same message once more, to the address on file now, and the row then shows
          the new result. <strong>Retry</strong> appears only when that channel is set up, and not for
          messages recorded before Marsad began keeping their text.
        </p>
      </>
    ),
  },
  {
    ...PRIVACY,
    id: 'privacy',
    legacy: ['help-privacy'],
    category: 'account',
    roles: ALL,
    summary: 'What Marsad keeps, what it throws away, and who can see what.',
    keywords: 'data video image clip password stored who can see',
  },
  {
    ...CONTACT,
    id: 'contact',
    legacy: ['help-contact'],
    category: 'account',
    roles: DIRECTORS,
    restricted: true,
    summary: 'How to reach the Marsad team.',
    keywords: 'support email phone hours',
  },
];

export const TOPIC = Object.fromEntries(TOPICS.map((topic) => [topic.id, topic]));
