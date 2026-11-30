// Workflow diagrams, drawn by FlowDiagram as a vertical flow (an ordered list, so a screen reader
// reads the steps in order). kind: start | step | key (the step that counts) | decision | end |
// stop (a refusal or failure). A decision's branches sit side by side, then the flow continues.
export const DIAGRAMS = {
  finalize: {
    title: 'From the camera to a final register',
    steps: [
      { kind: 'start', label: 'Take attendance', note: 'the class detected for right now' },
      { label: 'Start camera', note: 'recognised several times in a few seconds → AI · unreviewed' },
      { label: 'Review the lists', note: 'Confirm · Not present · Mark present · Dismiss' },
      { label: 'End session', note: 'or its scheduled end; this decides nothing' },
      { label: 'Waiting to be finalized', note: 'the session waits for you' },
      { kind: 'key', label: 'Finalize attendance', note: 'everyone not marked present becomes absent' },
      {
        kind: 'end',
        label: 'Attendance finalized',
        note: 'absences now count towards warnings and drop decisions; records can no longer change',
      },
    ],
  },
  exam: {
    title: 'An exam, from start to review',
    steps: [
      { kind: 'start', label: 'Start exam', note: 'every section in the hall, a duration and a grace window' },
      { label: 'Students arriving', note: 'the camera recognises arrivals; nobody is absent yet' },
      {
        kind: 'key',
        label: 'The register settles',
        note: 'grace window closes, Settle the register now, or End exam: anyone not seen is absent and notified',
      },
      { label: 'Monitoring', note: 'each seat: face not visible 25 s · more than one person 6 s · phone 3 s' },
      { label: 'Flagged for review', note: 'a red card, a row and a short clip' },
      {
        kind: 'decision',
        label: 'Your review',
        branches: [
          { label: 'Confirm', steps: [{ kind: 'end', label: 'Confirmed', note: 'recorded with who reviewed it' }] },
          {
            label: 'Dismiss',
            steps: [{ kind: 'end', label: 'Dismissed', note: 'its clip is deleted sooner' }],
          },
        ],
      },
      { kind: 'end', label: 'End exam', note: 'unreviewed flags wait under Ended — flags still to review' },
    ],
  },
  automation: {
    title: 'From an absence to a drop decision',
    steps: [
      { kind: 'start', label: 'An absence becomes final', note: 'Finalize attendance, or an exam register settling' },
      { label: 'Count the final absences', note: 'this student, this course, this semester' },
      {
        kind: 'key',
        label: 'Warning threshold reached',
        note: 'Attendance warning by email and WhatsApp to the student and their instructor, once',
      },
      {
        kind: 'key',
        label: 'Drop threshold reached',
        note: 'a drop decision for the instructor, inside Marsad only; never emailed',
      },
      {
        kind: 'decision',
        label: 'Your answer',
        branches: [
          {
            label: 'Yes, drop',
            steps: [
              { label: 'Drop in the SIS first' },
              {
                kind: 'decision',
                label: 'The SIS',
                branches: [
                  { label: 'accepts', steps: [{ kind: 'end', label: 'Dropped in Marsad too', note: 'tracking stops' }] },
                  {
                    label: 'refuses',
                    steps: [{ kind: 'stop', label: 'Nothing changes in Marsad', note: 'the error shows; try again' }],
                  },
                ],
              },
            ],
          },
          {
            label: 'No, keep',
            steps: [
              { label: 'Attendance reminder', note: 'email and WhatsApp to the student' },
              { kind: 'end', label: 'Asked again', note: 'after the set number of further absences' },
            ],
          },
        ],
      },
    ],
  },
};
