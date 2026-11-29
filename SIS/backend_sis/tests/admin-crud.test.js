import request from 'supertest';
import { afterAll, beforeEach, describe, expect, it } from 'vitest';

import { PASSWORD, SERVICE_KEY, bearer, buildContext, resetDatabase, seedFixture, tokenFor } from './helpers.js';

const ctx = buildContext();
let fx;
let asDirector;

beforeEach(async () => {
  await resetDatabase(ctx.prisma);
  fx = await seedFixture(ctx.prisma);
  asDirector = bearer(tokenFor(ctx, fx.director));
});
afterAll(() => ctx.prisma.$disconnect());

describe('director data entry (SIS admin UI API)', () => {
  it('creates a student with a login identity that can sign in', async () => {
    const res = await request(ctx.app)
      .post(`/universities/${fx.university.id}/students`)
      .set(asDirector)
      .send({ name: 'New Student', student_number: 'S99', email: 'New.Student@Test.example', password: 'initial-pass-1', phone: '+96171111111' });
    expect(res.status).toBe(201);
    expect(res.body).toMatchObject({ name: 'New Student', email: 'new.student@test.example', phone: '+96171111111', status: 'active' });

    const user = await ctx.prisma.user.findUnique({ where: { email: 'new.student@test.example' } });
    expect(user.role).toBe('student');
    expect(user.password_hash).not.toContain('initial-pass-1');

    const login = await request(ctx.app).post('/auth/login').send({ email: 'new.student@test.example', password: 'initial-pass-1' });
    expect(login.status).toBe(200);
  });

  it('rejects duplicate emails, duplicate student numbers, and bad phone formats', async () => {
    const base = { name: 'Dup', password: 'initial-pass-1' };
    const email = await request(ctx.app).post(`/universities/${fx.university.id}/students`).set(asDirector)
      .send({ ...base, student_number: 'S100', email: 'student1@test.example' });
    expect(email.status).toBe(409);

    const number = await request(ctx.app).post(`/universities/${fx.university.id}/students`).set(asDirector)
      .send({ ...base, student_number: 'S1', email: 'fresh@test.example' });
    expect(number.status).toBe(400);
    expect(number.body.error.details[0].path).toBe('student_number');

    const phone = await request(ctx.app).post(`/universities/${fx.university.id}/students`).set(asDirector)
      .send({ ...base, student_number: 'S101', email: 'fresh2@test.example', phone: '71 111 111' });
    expect(phone.status).toBe(400);
  });

  it('builds a course → section → schedule → enrollment chain', async () => {
    const course = await request(ctx.app).post(`/universities/${fx.university.id}/courses`).set(asDirector)
      .send({ course_code: 'csis222', course_name: 'Data Structures' });
    expect(course.status).toBe(201);
    expect(course.body.course_code).toBe('CSIS222');

    const section = await request(ctx.app).post(`/courses/${course.body.id}/sections`).set(asDirector)
      .send({ semester_id: fx.semester.id, section_name: 'A', instructor_id: fx.otherInstructor.instructor.id, room: 'B201' });
    expect(section.status).toBe(201);

    const badSlot = await request(ctx.app).post(`/sections/${section.body.id}/schedule`).set(asDirector)
      .send({ day_of_week: 'Monday', start_time: '09:30', end_time: '08:00' });
    expect(badSlot.status).toBe(400);

    const slot = await request(ctx.app).post(`/sections/${section.body.id}/schedule`).set(asDirector)
      .send({ day_of_week: 'Monday', start_time: '08:00', end_time: '09:30' });
    expect(slot.status).toBe(201);
    expect(slot.body).toMatchObject({ day_of_week: 'Monday', start_time: '08:00', end_time: '09:30' });

    const enroll = await request(ctx.app).post(`/sections/${section.body.id}/roster`).set(asDirector)
      .send({ student_id: fx.student2.student.id });
    expect(enroll.status).toBe(201);
    const again = await request(ctx.app).post(`/sections/${section.body.id}/roster`).set(asDirector)
      .send({ student_id: fx.student2.student.id });
    expect(again.status).toBe(200);

    const assigned = await request(ctx.app).get(`/instructors/${fx.otherInstructor.instructor.id}/assigned-sections`)
      .set(bearer(tokenFor(ctx, fx.otherInstructor)));
    expect(assigned.status).toBe(200);
    expect(assigned.body.map((s) => s.course_code)).toEqual(['CSIS222']);
  });

  it('re-enrolls a dropped student', async () => {
    const res = await request(ctx.app).post(`/sections/${fx.section.id}/roster`).set(asDirector)
      .send({ student_id: fx.droppedStudent.student.id });
    expect(res.status).toBe(200);
    expect(res.body).toMatchObject({ status: 'enrolled', dropped_at: null });
  });

  it('rejects references that belong to another university', async () => {
    const otherSemester = await ctx.prisma.semester.create({
      data: { university_id: fx.otherUniversity.id, name: 'Elsewhere', start_date: new Date('2026-09-01'), end_date: new Date('2026-12-01') },
    });
    const res = await request(ctx.app).post(`/courses/${fx.course.id}/sections`).set(asDirector)
      .send({ semester_id: otherSemester.id, section_name: 'Z' });
    expect(res.status).toBe(400);
    expect(res.body.error.details[0].path).toBe('semester_id');
  });

  it('updates university branding', async () => {
    const res = await request(ctx.app).patch(`/universities/${fx.university.id}`).set(asDirector)
      .send({ logo_url: 'https://cdn.example/new-logo.svg' });
    expect(res.status).toBe(200);
    expect(res.body.logo_url).toBe('https://cdn.example/new-logo.svg');
  });

  it('creates and validates semesters', async () => {
    const bad = await request(ctx.app).post('/semesters').set(asDirector)
      .send({ university_id: fx.university.id, name: 'Spring 2027', start_date: '2027-06-01', end_date: '2027-02-01' });
    expect(bad.status).toBe(400);
    const ok = await request(ctx.app).post('/semesters').set(asDirector)
      .send({ university_id: fx.university.id, name: 'Spring 2027', start_date: '2027-02-01', end_date: '2027-06-01' });
    expect(ok.status).toBe(201);
    expect(ok.body).toMatchObject({ start_date: '2027-02-01', end_date: '2027-06-01' });
  });

  it('refuses to delete a section that has enrollment history', async () => {
    const res = await request(ctx.app).delete(`/sections/${fx.section.id}`).set(asDirector);
    expect(res.status).toBe(409);
  });
});

describe('write access control', () => {
  const newCourse = { course_code: 'X1', course_name: 'X' };

  it('never lets the service key write (Marsad is read-only apart from the drop endpoint)', async () => {
    const res = await request(ctx.app).post(`/universities/${fx.university.id}/courses`)
      .set({ 'X-Service-Key': SERVICE_KEY }).send(newCourse);
    expect(res.status).toBe(401);
  });

  it('forbids instructors, students, and other universities’ directors', async () => {
    for (const user of [fx.instructor, fx.student1, fx.outsider]) {
      const res = await request(ctx.app).post(`/universities/${fx.university.id}/courses`)
        .set(bearer(tokenFor(ctx, user))).send(newCourse);
      expect(res.status).toBe(403);
    }
  });

  it('lets a director reset a student password', async () => {
    const res = await request(ctx.app).patch(`/students/${fx.student1.student.id}`).set(asDirector)
      .send({ password: 'brand-new-pass' });
    expect(res.status).toBe(200);
    const oldLogin = await request(ctx.app).post('/auth/login').send({ email: 'student1@test.example', password: PASSWORD });
    expect(oldLogin.status).toBe(401);
    const newLogin = await request(ctx.app).post('/auth/login').send({ email: 'student1@test.example', password: 'brand-new-pass' });
    expect(newLogin.status).toBe(200);
  });
});
