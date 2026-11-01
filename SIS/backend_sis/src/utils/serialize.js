// Converts Prisma records into the JSON shapes of the SIS API contract (spec §3.5).
// Dates are "YYYY-MM-DD", schedule times are "HH:MM" (university-local wall-clock time),
// timestamps are ISO-8601 UTC.

const pad = (n) => String(n).padStart(2, '0');

/** Postgres TIME columns come back from Prisma as Dates on 1970-01-01 UTC. */
export const timeToString = (date) => `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}`;
export const timeFromString = (hhmm) => new Date(`1970-01-01T${hhmm}:00.000Z`);

/** Postgres DATE columns come back from Prisma as Dates at UTC midnight. */
export const dateToString = (date) => date.toISOString().slice(0, 10);
export const dateFromString = (yyyymmdd) => new Date(`${yyyymmdd}T00:00:00.000Z`);

const timestamp = (date) => (date ? date.toISOString() : null);

export const serializeUniversity = (u) => ({
  id: u.id,
  name: u.name,
  logo_url: u.logo_url,
  created_at: timestamp(u.created_at),
});

export const serializeSemester = (s) => ({
  id: s.id,
  university_id: s.university_id,
  name: s.name,
  start_date: dateToString(s.start_date),
  end_date: dateToString(s.end_date),
});

/** Expects `student.user` to be included. */
export const serializeStudent = (s) => ({
  id: s.id,
  user_id: s.user_id,
  university_id: s.user.university_id,
  name: s.name,
  student_number: s.student_number,
  status: s.status,
  email: s.user.email,
  phone: s.user.phone,
});

/** Expects `instructor.user` to be included. */
export const serializeInstructor = (i) => ({
  id: i.id,
  user_id: i.user_id,
  university_id: i.user.university_id,
  name: i.name,
  email: i.user.email,
  phone: i.user.phone,
});

export const serializeCourse = (c) => ({
  id: c.id,
  university_id: c.university_id,
  course_code: c.course_code,
  course_name: c.course_name,
});

export const serializeSection = (s) => ({
  id: s.id,
  course_id: s.course_id,
  semester_id: s.semester_id,
  section_name: s.section_name,
  instructor_id: s.instructor_id,
  room: s.room,
});

export const serializeSchedule = (row) => ({
  id: row.id,
  section_id: row.section_id,
  day_of_week: row.day_of_week,
  start_time: timeToString(row.start_time),
  end_time: timeToString(row.end_time),
});

export const serializeEnrollment = (e) => ({
  id: e.id,
  student_id: e.student_id,
  section_id: e.section_id,
  enrolled_at: timestamp(e.enrolled_at),
  status: e.status,
  dropped_at: timestamp(e.dropped_at),
});
