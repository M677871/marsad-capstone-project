// Guided tutorials: one step at a time, the app's own labels in bold. Each ends with an optional
// knowledge check; every answer is stated in the topic's own text.
export const TUTORIALS = {
  attendance: {
    title: 'Take attendance, step by step',
    steps: [
      {
        title: 'Open Attendance',
        body: (
          <p>
            Choose <strong>Attendance</strong> in the menu. Under <strong>Right now</strong>,
            Marsad shows the class you are teaching at this moment, from your SIS timetable or an
            extra session. There is no course to pick. If nothing matches the current time, there
            is nothing to take attendance for.
          </p>
        ),
      },
      {
        title: 'Start the camera',
        body: (
          <p>
            Click <strong>Take attendance</strong>, then <strong>Start camera</strong>. The first
            time, your browser asks for permission to use the camera. Point it at the room.
          </p>
        ),
      },
      {
        title: 'Check what the camera marked',
        body: (
          <p>
            A student is marked present only after the camera recognises them several times in a
            few seconds. Those marks show under <strong>Present</strong> as{' '}
            <strong>AI · unreviewed</strong>. Click <strong>Confirm</strong> to accept one, or{' '}
            <strong>Not present</strong> if it is wrong.
          </p>
        ),
      },
      {
        title: 'Decide the close calls',
        body: (
          <p>
            <strong>Needs your decision</strong> lists faces that looked close to a student but not
            close enough: click <strong>Mark present</strong> or <strong>Dismiss</strong>. Anyone
            the camera missed is under <strong>Not seen yet</strong>; use{' '}
            <strong>Mark present</strong> for them.
          </p>
        ),
      },
      {
        title: 'End the session',
        body: (
          <p>
            <strong>End session</strong> stops the camera; a session also ends by itself at its
            scheduled end. Ending decides nothing: the session waits under{' '}
            <strong>Waiting to be finalized</strong>.
          </p>
        ),
      },
      {
        title: 'Finalize',
        body: (
          <p>
            Review the lists, then click <strong>Finalize attendance</strong>. Everyone not marked
            present becomes absent, and only now do those absences count. The class then shows{' '}
            <strong>Attendance finalized</strong>, and its records can no longer be changed.
          </p>
        ),
      },
    ],
    quiz: [
      {
        question: 'A student shows as AI · unreviewed. Is that their final record?',
        options: [
          'Yes, the camera’s mark is final',
          'No, nothing is final until you click Finalize attendance',
          'Yes, once you click End session',
        ],
        answer: 1,
        why: 'AI marks are a draft. Only Finalize attendance makes the register final.',
      },
      {
        question: 'When do absences start counting towards warning letters?',
        options: ['When the camera stops', 'When you click End session', 'When you click Finalize attendance'],
        answer: 2,
        why: 'Ending decides nothing. Absences exist only once the session is finalized.',
      },
      {
        question: 'The camera missed a student who is in the room. What do you do?',
        options: [
          'Nothing: they will be marked absent',
          'Find them under Not seen yet and click Mark present',
          'Ask a director to enroll them again first',
        ],
        answer: 1,
        why: 'You can always mark a student present yourself.',
      },
      {
        question: 'Can you take attendance again for a class you have already finalized?',
        options: ['Yes, as often as you like', 'No: its card shows Attendance finalized'],
        answer: 1,
        why: 'A class is finalized once; its register is then in Reports.',
      },
    ],
  },
  exam: {
    title: 'Run an exam, step by step',
    steps: [
      {
        title: 'Start the exam',
        body: (
          <p>
            On <strong>Proctoring</strong>, under <strong>Start an exam</strong>, tick every section
            sitting in the hall (they can belong to different courses). Set{' '}
            <strong>Duration (minutes)</strong> and <strong>Grace window (minutes)</strong> — 120
            and 15 unless you change them — and click <strong>Start exam</strong>.
          </p>
        ),
      },
      {
        title: 'Let students arrive',
        body: (
          <p>
            While the exam shows <strong>Students arriving</strong>, click{' '}
            <strong>Start camera</strong>. Recognised students show as <em>seen</em> with the time.
            Nobody is absent yet.
          </p>
        ),
      },
      {
        title: 'The register settles',
        body: (
          <p>
            When the grace window closes — at its time, when you click{' '}
            <strong>Settle the register now</strong>, or when you end the exam — anyone not
            recognised is marked absent. They and their own instructor each get an email and a
            WhatsApp message.
          </p>
        ),
      },
      {
        title: 'Monitoring',
        body: (
          <p>
            The exam now shows <strong>Monitoring</strong>. The camera watches each recognised
            student&apos;s seat: <strong>Face not visible</strong> for 25 seconds,{' '}
            <strong>More than one person</strong> for 6 seconds, or a <strong>Phone</strong> for 3
            seconds becomes a flag for you to review.
          </p>
        ),
      },
      {
        title: 'End the exam',
        body: (
          <p>
            <strong>End exam</strong> stops everything; an exam also ends at its scheduled end. If
            flags are still unreviewed, it stays under <strong>Ended — flags still to review</strong>{' '}
            until each is confirmed or dismissed.
          </p>
        ),
      },
    ],
    quiz: [
      {
        question: 'A student arrives ten minutes late, inside the grace window. How are they recorded?',
        options: ['Absent', 'Present: arriving within the grace window still counts', 'Flagged for review'],
        answer: 1,
        why: 'Latecomers are still recognised during the grace window.',
      },
      {
        question: 'When is a student who never arrived marked absent?',
        options: [
          'As soon as the exam starts',
          'When the register settles: the grace window closes, Settle the register now, or End exam',
          'Only after the exam report is opened',
        ],
        answer: 1,
        why: 'Nobody is absent while students are arriving.',
      },
      {
        question: 'How long must a phone stay in a seat before it is flagged, by default?',
        options: ['Any single frame', '3 seconds', '25 seconds'],
        answer: 1,
        why: 'Conditions have to last; a phone is flagged after 3 seconds, a missing face after 25.',
      },
      {
        question: 'A student is enrolled in two of the sections you ticked. What happens?',
        options: [
          'The exam starts and they are counted twice',
          'They are named and the exam is not started',
          'They are dropped from one section',
        ],
        answer: 1,
        why: 'Nobody can sit two papers at once, so Marsad names them and does not start.',
      },
    ],
  },
  flags: {
    title: 'Review a flag, step by step',
    steps: [
      {
        title: 'A flag appears',
        body: (
          <p>
            A red card appears at the top of the exam with the student, what was seen, the time and
            the confidence. <strong>Review</strong> takes you to its row;{' '}
            <strong>Acknowledge</strong> hides the card in this tab while the flag stays unreviewed.
          </p>
        ),
      },
      {
        title: 'Find it under Flagged for review',
        body: (
          <p>
            Each flag is listed under <strong>Flagged for review</strong>. Until you review it, the
            student&apos;s rows are tinted red, and the red number beside{' '}
            <strong>Proctoring</strong> in the menu counts it.
          </p>
        ),
      },
      {
        title: 'Watch the clip',
        body: (
          <p>
            The clip shows <em>Clip processing</em> until the moment is over. Then{' '}
            <strong>Watch clip</strong> plays it, from a few seconds before to a few seconds after,
            with the flagged moment marked.
          </p>
        ),
      },
      {
        title: 'Decide',
        body: (
          <p>
            A flag is something to look at, not a conclusion. Only you decide:{' '}
            <strong>Confirm</strong> or <strong>Dismiss</strong>, both beside the clip.
          </p>
        ),
      },
      {
        title: 'Flag something yourself',
        body: (
          <p>
            For anything the cameras cannot judge, press <strong>Flag incident</strong> beside a
            seated student, or for a whole camera. It becomes a flag like the others, with a clip
            of the seconds before and after the press.
          </p>
        ),
      },
    ],
    quiz: [
      {
        question: 'You click Acknowledge on a red card. What happens to the flag?',
        options: [
          'It is dismissed',
          'The card hides in this tab; the flag stays unreviewed',
          'It is confirmed',
        ],
        answer: 1,
        why: 'Only Confirm or Dismiss decides a flag.',
      },
      {
        question: 'Who can watch a flag’s clip?',
        options: [
          'Anyone signed in',
          'The flagged student',
          'The student’s own instructor and the directors',
        ],
        answer: 2,
        why: 'Clips are never shown to students and never leave Marsad.',
      },
      {
        question: 'Is a clip ever emailed or sent by WhatsApp?',
        options: ['Yes, to the instructor', 'No, never'],
        answer: 1,
        why: 'Clips stay inside Marsad.',
      },
    ],
  },
  reports: {
    title: 'Find what you need in Reports',
    steps: [
      {
        title: 'Choose the course',
        body: (
          <p>
            Open <strong>Reports</strong> and choose a <strong>Semester</strong> and a{' '}
            <strong>Course</strong>. Narrow it with <strong>Section</strong>, <strong>From</strong>{' '}
            and <strong>To</strong> if you like.
          </p>
        ),
      },
      {
        title: 'Read the Overview',
        body: (
          <p>
            <strong>Overview</strong> shows the course at a glance: attendance per session,{' '}
            <strong>Absence standing</strong>, <strong>Absences this semester</strong> (each bar
            coloured by standing) and <strong>A single day</strong>.
          </p>
        ),
      },
      {
        title: 'Look across sessions',
        body: (
          <p>
            <strong>Attendance Matrix</strong> puts every student against every session, with a
            legend for the marks.
          </p>
        ),
      },
      {
        title: 'Open one student',
        body: (
          <p>
            On <strong>Students</strong>, click a name to open their record: attendance timeline,
            drop decisions, notices, exams and manual changes.
          </p>
        ),
      },
      {
        title: 'Open an exam or a session, or export',
        body: (
          <p>
            <strong>Exams</strong> and <strong>Sessions</strong> list past ones:{' '}
            <strong>Open report</strong> or <strong>View register</strong>. Tables download with{' '}
            <strong>Export CSV</strong> or <strong>Export Excel</strong>.
          </p>
        ),
      },
    ],
    quiz: [
      {
        question: 'Are reports ever emailed?',
        options: ['Yes, every week', 'No, they are there when you open them'],
        answer: 1,
        why: 'Reports are always pulled, never pushed.',
      },
      {
        question: 'A session has not been finalized yet. Do its absences appear in reports?',
        options: ['Yes, as absences', 'No, only finalized sessions count'],
        answer: 1,
        why: 'A single day even says when a day is incomplete for this reason.',
      },
      {
        question: 'Where do you see one student’s drop decisions and notices?',
        options: ['On the Students tab, by clicking their name', 'Only on the Notifications page'],
        answer: 0,
        why: 'A student’s record collects their timeline, decisions, notices, exams and changes.',
      },
    ],
  },
  enrollment: {
    title: 'Enroll a face, step by step',
    steps: [
      {
        title: 'Open Face enrollment',
        body: (
          <p>
            In the menu under your name, choose <strong>Face enrollment</strong>, then choose the
            student. A student listed with an <em>older model</em> has to be enrolled again.
          </p>
        ),
      },
      {
        title: 'Give 3 to 5 photos',
        body: (
          <p>
            Click <strong>Start camera</strong> and <strong>Take photo</strong>, or choose image
            files. Each photo must show exactly one face.
          </p>
        ),
      },
      {
        title: 'Enroll',
        body: (
          <p>
            Click <strong>Enroll ‹student›</strong>. The photos must agree with each other. They are
            never stored: each becomes a set of numbers, and the image is discarded.
          </p>
        ),
      },
      {
        title: 'If Marsad asks about a look-alike',
        body: (
          <p>
            If the photos look like a student who is already enrolled, Marsad names them and asks.
            Choose <strong>Use a different photo</strong>, or for genuinely different people such as
            twins, <strong>These are different people (e.g. twins)</strong> with a written reason.
          </p>
        ),
      },
      {
        title: 'Check it works',
        body: (
          <p>
            Under <strong>Check it works</strong>, click <strong>Capture and check</strong> to see
            whether the student is recognised. <strong>Delete enrollment</strong> removes an
            enrollment.
          </p>
        ),
      },
    ],
    quiz: [
      {
        question: 'How many photos does an enrollment need?',
        options: ['1', '3 to 5', '10 or more'],
        answer: 1,
        why: 'Between 3 and 5, each with exactly one face.',
      },
      {
        question: 'Are the enrollment photos stored?',
        options: ['Yes, in the database', 'No, only the numbers made from them'],
        answer: 1,
        why: 'Each photo becomes a set of numbers the model can compare, and is discarded.',
      },
      {
        question: 'Marsad says the photos look like another enrolled student. Who decides?',
        options: ['Marsad, automatically', 'You, the director'],
        answer: 1,
        why: 'A resemblance is a question for a director, never a verdict.',
      },
    ],
  },
};
