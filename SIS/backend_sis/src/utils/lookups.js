import { badRequest, notFound } from './errors.js';

export async function findStudentOr404(prisma, id) {
  const student = await prisma.student.findUnique({ where: { id }, include: { user: true } });
  if (!student) throw notFound('Student');
  return student;
}

export async function findInstructorOr404(prisma, id) {
  const instructor = await prisma.instructor.findUnique({ where: { id }, include: { user: true } });
  if (!instructor) throw notFound('Instructor');
  return instructor;
}

export async function findCourseOr404(prisma, id) {
  const course = await prisma.course.findUnique({ where: { id } });
  if (!course) throw notFound('Course');
  return course;
}

/** Sections carry no university_id of their own; it is resolved through the course. */
export async function findSectionOr404(prisma, id) {
  const section = await prisma.courseSection.findUnique({ where: { id }, include: { course: true } });
  if (!section) throw notFound('Section');
  return section;
}

export async function findSemesterOr404(prisma, id) {
  const semester = await prisma.semester.findUnique({ where: { id } });
  if (!semester) throw notFound('Semester');
  return semester;
}

export async function assertUniversityExists(prisma, id) {
  const university = await prisma.university.findUnique({ where: { id } });
  if (!university) throw notFound('University');
  return university;
}

/** Validates that referenced semester/instructor ids belong to the given university. */
export async function assertSectionReferences(prisma, universityId, { semester_id, instructor_id }) {
  const problems = [];
  if (semester_id !== undefined) {
    const semester = await prisma.semester.findUnique({ where: { id: semester_id } });
    if (!semester || semester.university_id !== universityId) {
      problems.push({ path: 'semester_id', message: 'Semester not found in this university' });
    }
  }
  if (instructor_id) {
    const instructor = await prisma.instructor.findUnique({
      where: { id: instructor_id },
      include: { user: true },
    });
    if (!instructor || instructor.user.university_id !== universityId) {
      problems.push({ path: 'instructor_id', message: 'Instructor not found in this university' });
    }
  }
  if (problems.length) throw badRequest('Request validation failed', problems);
}

/** Student numbers are unique within a university (enforced here; the column lives on students). */
export async function assertStudentNumberFree(prisma, universityId, studentNumber, exceptStudentId) {
  const clash = await prisma.student.findFirst({
    where: {
      student_number: studentNumber,
      user: { university_id: universityId },
      ...(exceptStudentId ? { NOT: { id: exceptStudentId } } : {}),
    },
  });
  if (clash) {
    throw badRequest('Request validation failed', [
      { path: 'student_number', message: 'Student number already used in this university' },
    ]);
  }
}
