const longName = 'Alexandria Mariam de la Cruz Haddad Abou Khalil';
const longNumber = 'SIS2026000000000000017';
const longSection = 'Section A — Advanced research and software engineering laboratory';
const date = '2025-11-24';
const start = `${date}T07:30:00Z`;
const end = `${date}T09:30:00Z`;
const semester = { id: 'fall', name: 'Fall 2026' };
const course = { id: 'cs', course_code: 'CS401', course_name: 'Machine Learning and Distributed Systems Research' };
const thresholds = { warning: 3, drop: 5 };
const prompts = ['pending', 'yes', 'no', 'sis_failed'];
const students = Array.from({ length: 115 }, (_, index) => ({
  student_id: `student-${index}`,
  name: index === 0 ? longName : `Student ${String(index).padStart(3, '0')}`,
  student_number: index === 0 ? longNumber : `S20260${index}`,
  section_name: index === 0 ? longSection : 'A',
  enrollment_status: index === 1 ? 'dropped' : 'enrolled',
  threshold_status: ['drop', 'warning', 'ok'][index % 3],
  sessions_attended: index === 0 ? 1234567 : 7,
  absences: index === 0 ? 8 : index % 9,
  attendance_rate: index === 2 ? null : 0.91,
  occasions: index === 0 ? 1234575 : 10,
  warning_sent_at: index % 2 ? null : start,
  drop_prompt_status: prompts[index % (prompts.length + 1)] ?? null,
  drop_decided_at: index % 4 ? end : null,
  drop_decided_by_name: index === 3 ? longName : 'Dana Haddad',
  exam_absences: index % 2,
  flags: 3,
  flags_unreviewed: 1,
  last_seen: index % 2 ? null : end,
}));
const sessions = Array.from({ length: 36 }, (_, index) => ({
  session: {
    session_id: `session-${index}`,
    session_date: `2025-11-${String((index % 28) + 1).padStart(2, '0')}`,
    start_time: start,
    end_time: end,
    status: ['finalized', 'ended', 'active'][index % 3],
    finalized: index % 3 === 0,
    source: index % 2 ? 'adhoc' : 'schedule',
    section_names: index === 0 ? [longSection, 'Section B'] : ['A'],
  },
  present: 48,
  absent: 8,
  finalized_at: index % 3 === 0 ? end : null,
  finalized_by_name: longName,
}));
const cells = [
  { status: 'present', review_status: 'confirmed', marked_by: 'ai', confidence: 0.97, timestamp: start },
  { status: 'absent', review_status: 'confirmed', marked_by: 'ai', timestamp: end },
  { status: 'present', overridden: true, review_status: 'overridden', marked_by: 'instructor', marked_by_name: longName, timestamp: start },
  { status: 'absent', overridden: true, review_status: 'overridden', marked_by: 'instructor', marked_by_name: longName, timestamp: end },
  null,
];
const events = ['unreviewed', 'confirmed', 'dismissed'].map((review_status, index) => ({
  id: `flag-${index}`,
  event_type: ['instructor_flag', 'multiple_persons', 'face_not_visible'][index],
  timestamp: end,
  camera_label: 'Research Laboratory Camera — North Entrance',
  confidence: index === 0 ? null : 0.99,
  review_status,
  reviewed_by_name: index ? longName : null,
}));
const exam = {
  exam_id: 'exam-1', start_time: start, section_names: [longSection, 'Section B'],
  present: 48, absent: 8, pending: 1, flagged_students: 1, events_unreviewed: 1,
};
const examRows = students.slice(0, 4).map((student, index) => ({
  ...student,
  result: ['present', 'absent', 'pending', 'present'][index],
  arrival: index === 0 ? start : null,
  seat_zone: index === 0 ? 'North entrance — front left corner' : null,
  cameras: index === 0 ? events.map((event) => event.camera_label) : [],
  flag_count: index === 0 ? events.length : 0,
  flag_types: index === 0 ? events.map((event) => event.event_type) : [],
  unreviewed: 1, confirmed: 1, dismissed: 1,
  events: index === 0 ? events : [],
}));
const detail = {
  student: students[0],
  thresholds,
  timeline: cells.map((cell, index) => ({ cell, session: sessions[index].session })),
  prompts: prompts.map((status, index) => ({
    id: status, status, absence_count: 7 + index, created_at: start,
    decided_at: index ? end : null, decided_by_name: index ? longName : null,
    last_error: index === 3 ? 'The university system could not update this enrollment.' : null,
  })),
  notifications: ['pending', 'sent', 'failed'].map((status) => ({
    id: status, status, type: 'absence_warning', recipient_type: 'student', channel: 'email',
    created_at: end, error: status === 'failed' ? 'The recipient address was unavailable.' : null,
  })),
  exams: examRows.map(({ result, arrival, events }, index) => ({
    exam_id: `exam-${index + 1}`, result, start_time: start, first_detected_at: arrival, events,
  })),
  overrides: [{
    id: 'change', timestamp: end, action_type: 'attendance_override',
    previous: 'present', new: 'absent', performed_by_name: longName,
    reason: 'The instructor reconciled the session after checking the attendance sheet.',
  }],
};

function paginated(rows, query) {
  const page = Number(query.get('page') || 1);
  const pageSize = Number(query.get('page_size') || 25);
  return { rows: rows.slice((page - 1) * pageSize, page * pageSize), total: rows.length, page };
}

export async function routeReports(page, role, theme) {
  const requests = [];
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  await page.addInitScript(({ theme }) => {
    window.sessionStorage.setItem('mrsad.session', JSON.stringify({ kind: 'sis', token: 'report-fixture' }));
    window.localStorage.setItem('mrsad.theme', theme);
  }, { theme });

  await page.route((url) => url.pathname.startsWith('/api/'), async (route) => {
    const { pathname, searchParams: query } = new URL(route.request().url());
    const headers = {
      'access-control-allow-origin': '*',
      'access-control-allow-headers': 'authorization, content-type',
      'access-control-expose-headers': 'content-disposition',
    };
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    requests.push({ path: pathname, query });
    if (pathname === '/api/reports/export/students') {
      const format = query.get('format');
      return route.fulfill({
        headers: { ...headers, 'content-disposition': `attachment; filename="students.${format}"` },
        body: 'fixture file',
      });
    }
    const matchingStudents = students.filter((student) =>
      student.name.toLowerCase().includes(query.get('q')?.toLowerCase() ?? ''),
    );
    const group = query.get('group');
    const routes = {
      '/api/me': () => ({ role, profile: { name: 'Dana Haddad' } }),
      '/api/branding': () => ({ name: 'Demo University', logo_url: '/images/logo.png' }),
      '/api/attendance/current': () => ({
        session: { course, start_time: '09:30', end_time: '11:30', sections: [{ section_name: 'A' }], rooms: [] },
      }),
      '/api/attendance/pending-finalization': () => [],
      // The header's flag count (since 2026-11-28) reads running and ended exams.
      '/api/exams': () => [],
      '/api/exams/awaiting-review': () => [],
      '/api/adhoc-sessions': () => [],
      '/api/sections': () => [],
      '/api/reports/history': () => ({ semesters: [
        { semester, courses: [course, { ...course, id: 'math', course_code: 'MA402' }] },
        { semester: { id: 'spring', name: 'Spring 2026' }, courses: [course] },
      ] }),
      '/api/reports/sections': () => ({ sections: [{ id: 'a', section_name: longSection }, { id: 'b', section_name: 'B' }] }),
      '/api/reports/overview': () => ({
        students: 1234567, dropped_students: 1, sessions_finalized: 12, sessions_unfinalized: 24,
        attendance_rate: 0.93, records_settled: 1234575, at_or_above_warning: 20, at_or_above_drop: 8,
        pending_drop_decisions: 7, failed_drop_decisions: 1, events_awaiting_review: 1, thresholds,
      }),
      '/api/reports/semester': () => ({ rows: students.slice(0, 10) }),
      '/api/reports/daily': () => ({
        absences: [{ ...students[0], start_time: start, session_id: 'session-0' }],
        sessions_finalized: 1, sessions_awaiting_finalization: 1,
      }),
      '/api/reports/students': () => paginated(matchingStudents, query),
      '/api/reports/students/student-0': () => detail,
      '/api/reports/matrix': () => ({
        ...paginated(students.map((student) => ({
          student, cells: sessions.map((_, index) => cells[index % cells.length]),
          in_session: sessions.map((_, index) => index % 7 !== 0),
        })), query),
        sessions: sessions.map((row) => row.session),
      }),
      '/api/reports/sessions': () => paginated(sessions, query),
      '/api/reports/sessions/session-0/students': () => ({
        ...paginated(students.slice(0, cells.length).map((student, index) => ({ ...student, cell: cells[index] })), query),
        session: sessions[0],
      }),
      '/api/reports/exams': () => paginated([exam, { ...exam, exam_id: 'exam-2', provisional: true }], query),
      '/api/reports/exams/exam-1/students': () => ({
        ...paginated(examRows.filter((row) =>
          !group || group === 'all' || group === row.result || (group === 'flagged' && row.flag_count),
        ), query),
        exam, groups: { all: 4, present: 2, absent: 1, flagged: 1 }, unattributed: events.slice(2),
      }),
      '/api/exams/exam-1/events/flag-0/clip': () => ({ status: 'processing', can_watch: true }),
      '/api/me/records': () => ({
        courses: [{ ...students[0], course, semester }],
        sessions: cells.slice(0, 2).map((cell, index) => ({
          ...sessions[index].session, status: cell.status, course_code: course.course_code,
        })),
        exams: examRows.slice(0, 2).map((row, index) => ({
          exam_id: `exam-${index}`, start_time: start, course_code: course.course_code, status: row.result,
        })),
      }),
    };
    const fixture = routes[pathname];
    if (!fixture) {
      errors.push(`Unexpected fixture request: ${pathname}`);
      return route.fulfill({ status: 404, headers, json: { error: { message: 'Missing report fixture' } } });
    }
    return route.fulfill({ json: fixture(), headers });
  });
  return { errors, requests };
}

export { longName, longNumber };
