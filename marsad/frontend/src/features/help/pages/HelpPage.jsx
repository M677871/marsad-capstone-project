import { useAuth } from '../../../shared/auth/context.js';
import { SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { Topic } from '../components/Topic.jsx';

/**
 * Spec §4.12: the in-platform help.
 *
 * Written for the three people who use Mrsad, and shown to each only the parts that are theirs
 * — a student has no use for the drop-decision walkthrough, and an instructor should not have
 * to scroll past the enrollment steps only a director can take. Every statement here describes
 * what the platform actually does; when behaviour changes, this page changes with it (the tests
 * pin the parts that matter most).
 */

const SIGNING_IN = {
  id: 'help-signing-in',
  title: 'Signing in',
  body: (
    <>
      <p>
        Type your username or email and your SIS password on the sign-in page and choose{' '}
        <strong>Login</strong>. Mrsad passes them to your university&apos;s SIS in the background
        and never stores your password; the SIS answers with a signed pass that says who you are,
        and Mrsad checks that signature.
      </p>
      <p>
        Your role, your courses and your contact details all come from the SIS. If something is
        wrong or missing, it has to be corrected in the SIS — Mrsad picks up the change on its next
        sync.
      </p>
      <p>
        You stay signed in for this browser tab only. Closing the tab signs you out, and so does{' '}
        <strong>Sign out</strong> at the top right. The SIS&apos;s pass also expires after a
        working day, and then you simply sign in again.
      </p>
    </>
  ),
};

const DASHBOARD = {
  id: 'help-dashboard',
  title: 'Dashboard',
  body: (
    <>
      <p>
        The dashboard lists today&apos;s sessions that have not finished yet. A session disappears
        from it as soon as it ends, and a day with nothing scheduled is simply empty — that is not
        an error.
      </p>
      <p>
        Drop decisions waiting for you also appear here, grouped by course, under{' '}
        <strong>Needs your decision</strong>. They stay until you answer them.
      </p>
    </>
  ),
};

const ATTENDANCE = {
  id: 'help-attendance',
  title: 'Taking attendance',
  body: (
    <>
      <p>
        Open <strong>Attendance</strong>. Mrsad reads the time in your university&apos;s time zone
        and finds the session you are teaching right now, from your SIS timetable or from an extra
        session you added. There is no course to pick. If nothing matches the current time, the
        page says so and there is nothing to take attendance for. When several of your sections of
        the same course meet at the same time, they are one combined session, and each student is
        still recorded under their own section.
      </p>
      <ol>
        <li>
          Click <strong>Take attendance</strong>, then <strong>Start camera</strong>. Your browser
          asks for permission to use the camera the first time. Point it at the room.
        </li>
        <li>
          A student is marked present only after the camera has recognised them several times in a
          few seconds, so one lucky frame is never enough. Those marks show as{' '}
          <strong>AI · unreviewed</strong>. Click <strong>Confirm</strong> to accept one, or{' '}
          <strong>Not present</strong> if it is wrong.
        </li>
        <li>
          <strong>Needs your decision</strong> lists faces that looked close to a student but not
          close enough to mark on their own. Nothing is recorded until you click{' '}
          <strong>Mark present</strong> or <strong>Dismiss</strong>.
        </li>
        <li>
          <strong>Not seen yet</strong> is the rest of the roster. These students are not absent —
          not yet. Use <strong>Mark present</strong> for anyone the camera missed.
        </li>
        <li>
          <strong>End session</strong> stops the camera. A session also ends by itself at its
          scheduled end time. Ending decides nothing: the session moves to{' '}
          <strong>Waiting to be finalized</strong> on the Attendance page.
        </li>
        <li>
          <strong>Finalize attendance</strong> is the step that counts. Everyone not marked present
          becomes absent, and only then do those absences count towards warning letters and drop
          decisions. After you finalize, the session&apos;s records can no longer be changed, so
          review the lists first.
        </li>
      </ol>
      <p>
        Every change you make by hand is logged with who made it and what it replaced. Mrsad
        always records whether the model or a person set each mark.
      </p>
    </>
  ),
};

const EXTRA_SESSIONS = {
  id: 'help-extra-sessions',
  title: 'Extra sessions',
  body: (
    <p>
      Teaching outside your regular timetable, such as a make-up class? Under{' '}
      <strong>Extra sessions</strong> on the Attendance page, choose one of your own sections, a
      date and a start and end time, and click <strong>Add extra session</strong>. It cannot be in
      the past. When its time comes, it is detected like any other session. Extra sessions exist
      only in Mrsad and are never written back to the SIS. <strong>Remove</strong> deletes one you
      no longer need.
    </p>
  ),
};

const EXAMS = {
  id: 'help-exams',
  title: 'Exams and proctoring',
  body: (
    <>
      <p>
        On <strong>Proctoring</strong>, under <strong>Start an exam</strong>, tick every section
        sitting in the hall — they can belong to different courses. Then set the duration and the
        grace window (120 and 15 minutes unless you change them) and click{' '}
        <strong>Start exam</strong>. A student enrolled in two of the chosen sections is named and
        the exam is not started, because nobody can sit two papers at once.
      </p>
      <p>
        <strong>While students arrive</strong> (the grace window), click{' '}
        <strong>Start camera</strong>. Recognised students show as <em>seen</em> with the time.
        Nobody is absent yet. The register settles when the grace window closes: at its time, when
        you click <strong>Settle the register now</strong>, or when you end the exam. At that
        moment, anyone not recognised is marked absent. They and the instructor of their own
        section each get an email and a WhatsApp message, and the absence counts towards the
        course&apos;s warning and drop thresholds.
      </p>
      <p>
        <strong>During the exam</strong>, the camera watches each recognised student&apos;s seat
        for three conditions. A condition has to last before it is flagged, so a glance away does
        nothing. By default:
      </p>
      <ul>
        <li>
          <strong>Face not visible</strong>: someone is in the seat but no face has been seen for
          25 seconds. Students look down to write, so this one is deliberately slow.
        </li>
        <li>
          <strong>More than one person</strong>: two or more people in one seat for 6 seconds.
        </li>
        <li>
          <strong>Phone</strong>: a phone in the seat for 3 seconds.
        </li>
      </ul>
      <p>
        Each flag appears under <strong>Flagged for review</strong> with the time, the student,
        what was seen and how confident the model was. A flag is something to look at, not a
        conclusion. Only you decide: <strong>Confirm</strong> or <strong>Dismiss</strong>. A
        detection that could not be tied to a seat is kept and shown as <em>not identified</em>{' '}
        rather than guessed at.
      </p>
      <p>
        <strong>Each flag has a short clip</strong>: from a few seconds before the condition
        began to a few seconds after it ended, cropped to the student&apos;s seat. It shows{' '}
        <em>Clip processing</em> until the moment is over, then <strong>Watch clip</strong> opens
        it with the flagged moment marked, and Confirm and Dismiss beside it. Only the
        student&apos;s own instructor and the directors can watch it. Clips stay inside Mrsad —
        they are never emailed or sent by WhatsApp — and are deleted automatically: sooner for a
        dismissed flag than for a confirmed or unreviewed one. The exam start screen shows the
        exact periods.
      </p>
      <p>
        <strong>Flag incident</strong> is for anything the cameras cannot judge: press it beside a
        seated student, or for a whole camera, and it becomes a flag like the others, with a clip
        of the seconds before and after the press.
      </p>
      <p>
        <strong>End exam</strong> stops everything, and an exam also ends by itself at its
        scheduled end. An ended exam that still has flags nobody has reviewed stays on the
        Proctoring page under <strong>Ended — flags still to review</strong> until every flag is
        confirmed or dismissed.
      </p>
    </>
  ),
};

const ROOM_CAMERAS = {
  id: 'help-room-cameras',
  title: 'Extra room cameras',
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
        the code expires (three hours by default). The paired device can send pictures and nothing
        else: it never sees the roster, names or flags. Anyone who has the code can stream into
        the exam, so read it off the screen rather than messaging it. After too many wrong codes, a
        device has to wait up to ten minutes before trying again.
      </p>
    </>
  ),
};

const AUTOMATION = {
  id: 'help-automation',
  title: 'Absence warnings and drop decisions',
  body: (
    <>
      <p>
        Each course has three numbers, set by the director under{' '}
        <strong>Absence automation</strong>: when to warn, when to ask about dropping the student,
        and how often to ask again. A student&apos;s absence count is the number of their final
        absences in that course this semester — from finalized sessions and from settled exams. An
        absence from a session that is not finalized yet does not count.
      </p>
      <ul>
        <li>
          <strong>Warning letter.</strong> When the count reaches the warning threshold, the
          student and the instructor of their section each get an email and a WhatsApp message.
          This happens once per student per course.
        </li>
        <li>
          <strong>Drop decision.</strong> When the count reaches the drop threshold, the
          student&apos;s instructor is asked inside Mrsad, on the dashboard and as a live alert if
          Mrsad is open. This is never emailed, and the student is not told at this point.
        </li>
        <li>
          <strong>Yes</strong> drops the student in the SIS first and only then in Mrsad. If the
          SIS refuses or cannot be reached, nothing changes in Mrsad, the error is shown, and the
          question stays open so you can try again.
        </li>
        <li>
          <strong>No</strong> keeps the student. They get a reminder by email and WhatsApp, and
          you are asked again after the set number of further absences.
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
};

const NOTIFICATIONS = {
  id: 'help-notifications',
  title: 'Notifications',
  body: (
    <p>
      <strong>Notifications</strong> in the menu under your name lists every warning letter,
      reminder and exam-absence notice Mrsad tried to send, with its channel and result. If email
      or WhatsApp is not set up on the server, the page says so, and those messages are recorded
      as <em>failed</em> rather than quietly skipped. A message also fails when the SIS has no
      address or phone number for the person. The number has to be in international format
      (+961…), and it is corrected in the SIS.
    </p>
  ),
};

const REPORTS = {
  id: 'help-reports',
  title: 'Reports',
  body: (
    <>
      <p>
        Reports are there when you open them and are never emailed. Choose a semester and a
        course, then:
      </p>
      <ul>
        <li>
          <strong>Absences this semester</strong> lists every student with at least one absence.
          The count is the same one the warning letters use. The attendance rate is over the
          finalized sessions and exams the student was on the roster for, so someone who joined in
          week five is not shown as missing weeks one to four. The total is shown beside each
          percentage.
        </li>
        <li>
          <strong>A single day</strong> shows who was absent that day, from finalized sessions
          only. If a session that day has not been finalized, the report says so, because its
          absences do not exist yet.
        </li>
        <li>
          <strong>Past sessions</strong> and <strong>Past exams</strong> open the full record of
          each one. An exam report lists who was present, who was absent and every flag with its
          review. An exam that is still running is marked as not settled yet.
        </li>
      </ul>
    </>
  ),
};

const DIRECTOR_TOOLS = {
  id: 'help-director',
  title: 'Director tools',
  body: (
    <>
      <p>
        As a director you see every course and section in your university, and two extra pages in
        the menu under your name:
      </p>
      <ul>
        <li>
          <strong>Face enrollment.</strong> Choose a student and give 3 to 5 photos, taken with the
          camera or chosen from files. Each photo must show exactly one face, and the photos must
          agree with each other. Then use <strong>Check it works</strong> to capture the student
          once more and see whether they are recognised. The photos themselves are never stored:
          each one becomes a set of numbers the model can compare, and the image is discarded. A
          student listed with an <em>older model</em> was enrolled before the recognition model
          changed and has to be enrolled again.
        </li>
        <li>
          <strong>Absence automation.</strong> The warning, drop and ask-again numbers for each
          course. A change applies from the next absence onwards.
        </li>
      </ul>
    </>
  ),
};

const STUDENT_ATTENDANCE = {
  id: 'help-student-attendance',
  title: 'Your attendance',
  body: (
    <>
      <p>
        You do not need to do anything. In class, your instructor&apos;s camera recognises you, and
        your instructor reviews the result before it becomes your record. In an exam, the room
        camera recognises you as you arrive. Arriving within the grace window still counts as
        present.
      </p>
      <p>You may receive these messages, by email and by WhatsApp:</p>
      <ul>
        <li>
          <strong>Absence warning</strong>, when your absences in a course reach the level your
          university has set.
        </li>
        <li>
          <strong>Reminder</strong>, if your instructor decided to keep you in a course after
          further absences.
        </li>
        <li>
          <strong>Exam absence</strong>, if you were not recognised by the time an exam&apos;s grace
          window closed.
        </li>
      </ul>
      <p>
        <strong>Reports</strong> shows your own record, and only yours: each course&apos;s
        attendance rate and every finalized session and exam. A session your instructor has not
        finalized yet does not appear. If something looks wrong, speak to your instructor.
      </p>
      <p>
        Exams are recorded for integrity review. If the system or an invigilator flags something
        during an exam, a short video of that moment is kept for your instructor to review, and
        deleted automatically after a period your university sets. Nothing else from the cameras
        is kept.
      </p>
    </>
  ),
};

const PRIVACY = {
  id: 'help-privacy',
  title: 'Privacy',
  body: (
    <ul>
      <li>
        Lectures store no video or image: camera frames are analysed and thrown away, and
        enrollment photos are turned into numbers and discarded.
      </li>
      <li>
        Exams are recorded for integrity review: when something is flagged, a short clip of that
        moment is kept so that a person can look before deciding anything. Clips are shown only
        inside Mrsad, to the student&apos;s own instructor and the directors — never to students,
        never emailed or sent by WhatsApp — and are deleted automatically after a set period.
      </li>
      <li>
        Mrsad never stores your SIS password: it passes it to the SIS once, when you sign in. The
        SIS stays the record of who is enrolled where.
        Mrsad only reads from it, except for dropping a student after an instructor says Yes.
      </li>
      <li>
        Students see only their own records. Instructors see their own sections, and directors see
        their own university.
      </li>
      <li>
        Everything the model suggests stays a suggestion until a person confirms it.
      </li>
    </ul>
  ),
};

const TROUBLESHOOTING_TEACHING = {
  id: 'help-troubleshooting',
  title: 'If something is not working',
  body: (
    <dl className="help-faq">
      <dt>&ldquo;There is no session scheduled right now.&rdquo;</dt>
      <dd>
        Mrsad found nothing on your timetable at this moment in the university&apos;s time zone.
        Check the section&apos;s schedule in the SIS, or add an extra session.
      </dd>
      <dt>The camera does not start.</dt>
      <dd>
        Allow camera access when the browser asks, or in its site settings. Close any other app
        that is using the camera. Browsers only allow cameras on secure (https) pages, so ask your
        administrator if the address does not start with https.
      </dd>
      <dt>A student is never recognised.</dt>
      <dd>
        They may not be enrolled, or enrolled with an older model: a director can check under Face
        enrollment. Good light on faces and a camera that is not too far away both help. You can
        always mark them present yourself.
      </dd>
      <dt>An error says the face recognition model is not loaded.</dt>
      <dd>
        The recognition model is not running on the server. Everything else keeps working, and you
        can take attendance by hand. Tell your administrator.
      </dd>
      <dt>A message shows as failed.</dt>
      <dd>
        Either email or WhatsApp is not set up on the server, or the SIS has no valid address or
        international-format phone number for that person. The reason is on the Notifications
        page.
      </dd>
      <dt>A Yes to a drop decision failed.</dt>
      <dd>
        The SIS refused or was unreachable. Nothing was changed in Mrsad, and the decision stays
        open. Try again later.
      </dd>
      <dt>&ldquo;Too many pairing attempts.&rdquo;</dt>
      <dd>Wait up to ten minutes on that device, then enter the code again, carefully.</dd>
    </dl>
  ),
};

const TROUBLESHOOTING_STUDENT = {
  id: 'help-troubleshooting',
  title: 'If something is not right',
  body: (
    <dl className="help-faq">
      <dt>My record is missing a session.</dt>
      <dd>It appears once your instructor finalizes it.</dd>
      <dt>I was marked absent but I was there.</dt>
      <dd>Speak to your instructor.</dd>
      <dt>I am not getting any messages.</dt>
      <dd>
        Messages go to the email address and phone number the SIS holds for you. Ask your
        university to correct them there.
      </dd>
    </dl>
  ),
};

const TEACHING_TOPICS = [
  SIGNING_IN,
  DASHBOARD,
  ATTENDANCE,
  EXTRA_SESSIONS,
  EXAMS,
  ROOM_CAMERAS,
  AUTOMATION,
  NOTIFICATIONS,
  REPORTS,
];

function topicsFor(role) {
  if (role === 'student') {
    return [SIGNING_IN, STUDENT_ATTENDANCE, PRIVACY, TROUBLESHOOTING_STUDENT];
  }
  if (role === 'director') {
    return [...TEACHING_TOPICS, DIRECTOR_TOOLS, PRIVACY, TROUBLESHOOTING_TEACHING];
  }
  if (role === 'instructor') return [...TEACHING_TOPICS, PRIVACY, TROUBLESHOOTING_TEACHING];
  return [SIGNING_IN, PRIVACY]; // until we know who is asking
}

const ROLE_NAME = { student: 'students', instructor: 'instructors', director: 'directors' };

export default function Help() {
  const { me } = useAuth();
  const topics = topicsFor(me?.role);

  return (
    <>
      <h1>Help</h1>
      {me?.role && <p className="meta">Help for {ROLE_NAME[me.role]}.</p>}

      <nav aria-label="Help topics" className="help-contents">
        <SectionLabel>Contents</SectionLabel>
        <ol>
          {topics.map((topic) => (
            <li key={topic.id}>
              <a href={`#${topic.id}`}>{topic.title}</a>
            </li>
          ))}
        </ol>
      </nav>

      {topics.map((topic) => (
        <Topic key={topic.id} id={topic.id} title={topic.title}>
          {topic.body}
        </Topic>
      ))}
    </>
  );
}
